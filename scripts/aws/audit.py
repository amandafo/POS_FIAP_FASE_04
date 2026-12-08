"""Read live cloud state and current evidence; deferred items are explicit."""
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
    data = json.loads((OUT / "incident.json").read_text())
    age = (datetime.now(timezone.utc) - datetime.fromisoformat(data["finished_at"])).total_seconds()
    return must(data["status"] == "PASS" and data["api_recovered"] and data["pagerduty_trigger_accepted"] and data["pagerduty_resolve_accepted"] and 0 <= age < 3600, "Incidente atual: alerta Firing, rollout automatico, API recuperada e Events API aceitando trigger/resolve")


def privileges():
    role = command("kubectl", "-n", "togglemaster", "get", "role", "restart-flag-service", "-o", "json")
    return must(len(role["rules"]) == 1 and role["rules"][0]["resourceNames"] == ["flag-service"] and set(role["rules"][0]["verbs"]) == {"get", "patch"}, "Automacao restrita ao Deployment flag-service, sem exclusao de recursos")


for title, fn in [("Infraestrutura gerenciada", infrastructure), ("Terraform e state independente", terraform), ("GitOps e Helm", gitops), ("Aplicacoes e ECR", workloads), ("Metricas via Collector", metrics), ("Logs via Collector", logs), ("E2E e tracing", distributed_trace), ("Alerta e self-healing", incident), ("RBAC restrito", privileges)]:
    run(title, fn)
for title, detail in [("APM comercial", "Comprovar trace e Service Map reais no New Relic; Tempo nao substitui o requisito."), ("Dashboard e incidente visuais", "Capturar Grafana com dados atuais e conferir incidente AWS no PagerDuty.")]:
    results.append({"requirement": title, "status": "PENDING", "detail": detail})
results.append({"requirement": "Discord", "status": "DEFERRED", "detail": "Excluido da meta pelo usuario em 08/12; permanece requisito da atividade para a entrega posterior."})
results.append({"requirement": "GitHub e gravacao do video", "status": "DEFERRED", "detail": "Publicacao e gravacao posteriores; preparar codigo local e roteiro de 10 minutos."})
(OUT / "audit.json").write_text(json.dumps({"timestamp": datetime.now(timezone.utc).isoformat(), "results": results}, indent=2, ensure_ascii=False) + "\n")
for result in results:
    print(f"[{result['status']}] {result['requirement']}: {result['detail']}")
raise SystemExit(1 if any(r["status"] == "FAIL" for r in results) else 2 if any(r["status"] == "PENDING" for r in results) else 0)
