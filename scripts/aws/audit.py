"""Read live cloud state and current evidence; deferred items are explicit."""
import argparse
import json
import os
import subprocess
import urllib.parse
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
OUT = ROOT / ".local/aws/evidence"
OUT.mkdir(parents=True, exist_ok=True)
results = []
expected = {"auth-service", "flag-service", "targeting-service", "evaluation-service", "analytics-service"}
parser = argparse.ArgumentParser()
parser.add_argument("--recorded-incident", action="store_true", help="Audit the recorded incident without injecting another failure.")
parser.add_argument("--with-discord", action="store_true", help="Audit the incident executed with --require-discord.")
args = parser.parse_args()
incident_out = OUT / "discord-incident" if args.with_discord else OUT


def command(*args):
    return json.loads(subprocess.check_output(args, text=True).strip() or "null")


def fetch(url):
    with urllib.request.urlopen(url, timeout=15) as response:
        return json.load(response)


def must(condition, detail):
    assert condition, detail
    return detail


def run(title, fn):
    try:
        results.append({"requirement": title, "status": "PASS", "detail": fn()})
    except Exception as exc:
        results.append({"requirement": title, "status": "FAIL", "detail": str(exc)})


def infrastructure():
    cluster = command("aws", "eks", "describe-cluster", "--name", "togglemaster-fase04")["cluster"]
    databases = command("aws", "rds", "describe-db-instances")["DBInstances"]
    dbs = {d["DBInstanceIdentifier"] for d in databases if d["DBInstanceStatus"] == "available" and not d["PubliclyAccessible"] and d["StorageEncrypted"]}
    redis = command("aws", "elasticache", "describe-cache-clusters")["CacheClusters"]
    identity = command("aws", "sts", "get-caller-identity")
    return must(identity["Account"] == os.environ.get("PHASE4_AWS_ACCOUNT_ID", "027841727219") and cluster["status"] == "ACTIVE" and {"togglemaster-fase04-auth", "togglemaster-fase04-flag", "togglemaster-fase04-targeting"} <= dbs and any(d["CacheClusterId"] == "togglemaster-fase04-redis" and d["CacheClusterStatus"] == "available" for d in redis), "EKS ativo, tres RDS privados e criptografados e Redis gerenciado disponiveis na conta esperada")


def terraform():
    result = subprocess.run(["terraform", "-chdir=infra-aws", "plan", "-var=install_platform=true", "-input=false", "-detailed-exitcode", "-no-color"], text=True, capture_output=True)
    (OUT / "terraform-plan.txt").write_text(result.stdout + result.stderr)
    return must(result.returncode == 0, "Terraform AWS sem alteracoes pendentes; exit=" + str(result.returncode))


def gitops():
    applications = command("kubectl", "-n", "argocd", "get", "applications", "-o", "json")["items"]
    healthy = {a["metadata"]["name"] for a in applications if a.get("status", {}).get("sync", {}).get("status") == "Synced" and a.get("status", {}).get("health", {}).get("status") == "Healthy"}
    return must({"fase04-aws-root", "togglemaster-aws", "monitoring", "loki"} <= healthy, "ArgoCD Synced/Healthy: " + ", ".join(sorted(healthy)))


def workloads():
    services = command("kubectl", "-n", "togglemaster", "get", "services", "-o", "json")["items"]
    assert all(s["spec"]["type"] == "ClusterIP" for s in services if s["metadata"]["name"] in expected), "Service de aplicacao exposto externamente"
    deployments = command("kubectl", "-n", "togglemaster", "get", "deployments", "-o", "json")["items"]
    ready = {d["metadata"]["name"] for d in deployments if d.get("status", {}).get("availableReplicas", 0) >= 1}
    for d in deployments:
        if d["metadata"]["name"] in expected:
            for c in d["spec"]["template"]["spec"]["containers"]:
                assert ".dkr.ecr." in c["image"] and ":bootstrap" not in c["image"], c["image"]
                env = {e["name"]: e.get("value", "") for e in c.get("env", [])}
                assert not any(name.endswith("ENDPOINT_URL") for name in env), "Endpoint de emulador em workload AWS"
    return must(expected <= ready, "Cinco servicos disponiveis com imagens ECR e sem endpoints de emuladores")


def metrics():
    query = "sum by(service_name) (app_http_requests_total)"
    data = fetch("http://127.0.0.1:19090/api/v1/query?" + urllib.parse.urlencode({"query": query}))["data"]["result"]
    names = {d["metric"]["service_name"] for d in data}
    return must(expected - {"analytics-service"} <= names, "Metricas HTTP dos quatro produtores via OTel; analytics e consumidor assincrono")


def logs():
    data = fetch("http://127.0.0.1:23100/loki/api/v1/query_range?" + urllib.parse.urlencode({"query": '{k8s_namespace_name="togglemaster"}', "limit": 10}))["data"]["result"]
    (OUT / "loki.json").write_text(json.dumps(data, indent=2))
    return must(bool(data), "Logs de containers AWS recebidos pelo agente OTel e consultados no Loki")


def distributed_trace():
    e2e = json.loads((OUT / "e2e.json").read_text())
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(e2e["timestamp"])).total_seconds()
    trace = fetch("http://127.0.0.1:23200/api/traces/" + e2e["trace_id"])
    names = {a["value"]["stringValue"] for b in trace.get("batches", []) for a in b.get("resource", {}).get("attributes", []) if a["key"] == "service.name"}
    return must(e2e["status"] == "PASS" and e2e["environment"] == "aws-fase04" and 0 <= age < 3600 and expected <= names, "Trace atual dos cinco servicos e evento correlacionado no DynamoDB gerenciado")


def incident():
    data = json.loads((incident_out / "incident.json").read_text())
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(data["finished_at"])).total_seconds()
    must(data["status"] == "PASS" and data["api_recovered"] and data["pagerduty_trigger_accepted"] and data["pagerduty_resolve_accepted"], "Executar primeiro o teste de incidente")
    if not args.recorded_incident:
        must(0 <= age < 3600, "Incidente registrado ha mais de uma hora. Execute o teste ou use --recorded-incident.")
    original = set(data["original_pods"])
    replacements = set(data["replacement_pods"])
    fingerprints = set(data["alert_fingerprints"])
    alerts = json.loads((incident_out / "alert-firing.json").read_text())
    events = [json.loads(line) for line in (incident_out / "self-healing.log").read_text().splitlines() if line.startswith("{")]
    for status in ("firing", "resolved"):
        must(any(e.get("event") == "pagerduty_accepted" and e.get("status") == status and e.get("fingerprint") in fingerprints for e in events), "Evento PagerDuty sem correlacao: " + status)
    must(any(e.get("event") == "rollout_restart" and e.get("deployment") == "flag-service" for e in events), "Rollout automatico ausente dos logs")
    must(original and replacements and original.isdisjoint(replacements) and any(a.get("fingerprint") in fingerprints and a.get("status", {}).get("state") == "active" for a in alerts), "Alerta ativo ou troca de pod ausente da evidencia")
    if args.with_discord:
        accepted = {e.get("status") for e in events if e.get("event") == "chatops_accepted"}
        must(data.get("discord") == "ACCEPTED" and {"firing", "resolved"} <= accepted, "Discord nao confirmou abertura e resolucao")
    return "Incidente de " + data["finished_at"] + ": alerta ativo, rollout, API recuperada e trigger/resolve correlacionados"


def privileges():
    role = command("kubectl", "-n", "togglemaster", "get", "role", "restart-flag-service", "-o", "json")
    return must(len(role["rules"]) == 1 and role["rules"][0]["resourceNames"] == ["flag-service"] and set(role["rules"][0]["verbs"]) == {"get", "patch"}, "Automacao restrita ao Deployment flag-service, sem exclusao de recursos")


def dashboard():
    health = fetch("http://127.0.0.1:23000/api/health")
    must(health.get("database") == "ok", "Grafana indisponivel")
    visual = json.loads((OUT / "visual.json").read_text())["dashboard"]
    return must(visual["verified"] and all((OUT / name).stat().st_size > 0 for name in visual["screenshots"]), "Grafana saudavel e capturas do dashboard AWS disponiveis")


def security():
    data = json.loads((OUT / "security.json").read_text())
    images = json.loads((ROOT / ".local/aws/images.json").read_text())
    return must(data["status"] == "PASS" and data["images"] == images, "Testes, lint, SAST e scans das seis imagens atuais aprovados")


for title, fn in [("Infraestrutura gerenciada", infrastructure), ("Terraform e state independente", terraform), ("GitOps e Helm", gitops), ("Aplicacoes e ECR", workloads), ("Metricas via Collector", metrics), ("Logs via Collector", logs), ("E2E e tracing", distributed_trace), ("Alerta e self-healing", incident), ("RBAC restrito", privileges), ("Dashboard Grafana", dashboard), ("DevSecOps", security)]:
    run(title, fn)
visual_path = OUT / "visual.json"
visual = json.loads(visual_path.read_text()) if visual_path.exists() else {}
e2e_path = OUT / "e2e.json"
current_trace = json.loads(e2e_path.read_text()).get("trace_id") if e2e_path.exists() else None
apm = visual.get("new_relic", {})
apm_map = (
    expected <= set(apm.get("services", []))
    and (OUT / "trace-newrelic.jpg").is_file()
    and (OUT / "service-map-newrelic.jpg").is_file()
)
apm_proved = bool(current_trace) and apm.get("trace_id") == current_trace and apm_map
apm_detail = "Trace AWS e Service Map dos cinco servicos verificados no New Relic"
nrql_path = OUT / "newrelic-rehearsal.json"
if args.with_discord and not apm_proved and nrql_path.is_file():
    nrql = json.loads(nrql_path.read_text())
    apm_proved = bool(current_trace) and nrql.get("trace_id") == current_trace and expected <= set(nrql.get("spans_by_service", {})) and apm_map
    apm_detail = "Trace AWS atual dos cinco servicos confirmado por NRQL. Service Map preservado da execucao anterior."
results.append({
    "requirement": "APM comercial",
    "status": "PASS" if apm_proved else "PENDING",
    "detail": apm_detail if apm_proved else "Comprovar trace e Service Map reais no New Relic.",
})
incident_path = incident_out / "incident.json"
incident_data = json.loads(incident_path.read_text()) if incident_path.exists() else {}
fingerprints = incident_data.get("alert_fingerprints", [])
pagerduty = visual.get("pagerduty_aws", {})
incident_proved = (
    pagerduty.get("alert_key") in fingerprints
    and pagerduty.get("incident_id")
    and pagerduty.get("status") == "resolved"
    and (OUT / "pagerduty-aws.png").is_file()
)
if args.with_discord:
    verified_at = pagerduty.get("verified_at")
    started_at = incident_data.get("started_at")
    incident_proved = (
        incident_proved and verified_at and started_at
        and datetime.fromisoformat(verified_at) >= datetime.fromisoformat(started_at)
    )
results.append({
    "requirement": "Incidente AWS no painel PagerDuty",
    "status": "PASS" if incident_proved else "PENDING",
    "detail": "Incidente resolvido e correlacionado pelo Alert Key no PagerDuty" if incident_proved else "Conferir no PagerDuty o incidente associado ao fingerprint do alerta AWS.",
})
if args.with_discord:
    results.append({"requirement": "Discord", "status": "PASS" if any(r["requirement"] == "Alerta e self-healing" and r["status"] == "PASS" for r in results) else "FAIL", "detail": "Aceitacao das notificacoes FIRING e RESOLVED no teste de incidente com Discord."})
else:
    results.append({"requirement": "Discord", "status": "DEFERRED", "detail": "Execute incident.py --require-discord e rode a auditoria com --with-discord para verificar ChatOps."})
results.append({"requirement": "GitHub e gravacao do video", "status": "DEFERRED", "detail": "Publicacao e gravacao posteriores; preparar codigo local e roteiro de 10 minutos."})
audit_file = "audit-discord.json" if args.with_discord else "audit.json"
(OUT / audit_file).write_text(json.dumps({"timestamp": datetime.now(timezone.utc).isoformat(), "results": results}, indent=2, ensure_ascii=False) + "\n")
for result in results:
    print(f"[{result['status']}] {result['requirement']}: {result['detail']}")
raise SystemExit(1 if any(r["status"] == "FAIL" for r in results) else 2 if any(r["status"] == "PENDING" for r in results) else 0)
