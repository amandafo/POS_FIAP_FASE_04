"""Inject a disposable failure and prove that the receiver replaces the pod."""
import argparse
import json
import subprocess
import time
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

root = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument("--require-discord", action="store_true", help="Require Discord to accept both incident notifications.")
args = parser.parse_args()
out = root / ".local/aws/evidence"
if args.require_discord:
    out /= "discord-incident"
out.mkdir(parents=True, exist_ok=True)
started = datetime.now(timezone.utc)
start_text = started.isoformat().replace("+00:00", "Z")
secret = json.loads(subprocess.check_output(["aws", "secretsmanager", "get-secret-value", "--secret-id", "togglemaster/fase04/application", "--query", "SecretString", "--output", "text"], text=True))


def kubectl(*args):
    return subprocess.check_output(["kubectl", *args], text=True)


def pods():
    data = json.loads(kubectl("-n", "togglemaster", "get", "pods", "-l", "app.kubernetes.io/name=flag-service", "-o", "json"))
    return {item["metadata"]["uid"] for item in data["items"] if not item["metadata"].get("deletionTimestamp") and item.get("status", {}).get("phase") == "Running"}


def fetch(url):
    with urllib.request.urlopen(url, timeout=5) as response:
        return json.load(response)


def receiver_events(logs):
    for line in logs.splitlines():
        try:
            yield json.loads(line)
        except ValueError:
            continue


original = pods()
assert original, "Nenhum pod flag-service disponivel antes do incidente"
kubectl("-n", "togglemaster", "exec", "deployment/flag-service", "--", "touch", "/tmp/inject-failure")
alerts = []
replacements = set()
try:
    for attempt in range(180):
        request = urllib.request.Request("http://127.0.0.1:18002/flags", headers={"Authorization": "Bearer " + secret["SERVICE_API_KEY"]})
        try:
            urllib.request.urlopen(request, timeout=3).close()
        except OSError:
            pass
        try:
            active = [a for a in fetch("http://127.0.0.1:19093/api/v2/alerts") if a["labels"].get("alertname") == "ToggleMasterHighErrorRate" and a["status"]["state"] == "active"]
            if active:
                alerts = active
                (out / "alert-firing.json").write_text(json.dumps(alerts, indent=2) + "\n")
        except OSError:
            pass
        replacements = pods() - original
        if replacements:
            break
        time.sleep(2)
    assert replacements, "Self-healing nao substituiu o pod em 6 minutos"
    kubectl("-n", "togglemaster", "rollout", "status", "deployment/flag-service", "--timeout=180s")
    subprocess.run(["bash", "scripts/aws/open.sh"], cwd=root, check=True)
    time.sleep(3)
    request = urllib.request.Request("http://127.0.0.1:18002/flags", headers={"Authorization": "Bearer " + secret["SERVICE_API_KEY"]})
    with urllib.request.urlopen(request, timeout=15) as response:
        assert response.status == 200
    logs = kubectl("-n", "observability", "logs", "deployment/self-healing", "--since-time=" + start_text)
    (out / "self-healing.log").write_text(logs)
    events = list(receiver_events(logs))
    assert any(e.get("event") == "rollout_restart" for e in events), "Pod mudou sem prova da acao do receiver"
    assert any(e.get("event") == "pagerduty_accepted" and e.get("status") == "firing" for e in events), "PagerDuty nao confirmou o trigger"
    assert alerts, "Alerta Firing nao foi capturado"
    fingerprints = {a["fingerprint"] for a in alerts}
    assert any(e.get("event") == "pagerduty_accepted" and e.get("fingerprint") in fingerprints for e in events), "Evento PagerDuty nao corresponde ao alerta capturado"
    resolved = False
    for attempt in range(120):
        logs = kubectl("-n", "observability", "logs", "deployment/self-healing", "--since-time=" + start_text)
        resolution_events = {e.get("event") for e in receiver_events(logs) if e.get("status") == "resolved"}
        resolved = "pagerduty_accepted" in resolution_events
        discord_finished = bool(resolution_events & {"chatops_accepted", "chatops_failed"})
        if resolved and (not args.require_discord or discord_finished):
            break
        time.sleep(2)
    (out / "self-healing.log").write_text(logs)
    assert resolved, "API recuperou, mas resolucao do PagerDuty nao foi confirmada"
    discord_statuses = {e.get("status") for e in receiver_events(logs) if e.get("event") == "chatops_accepted"}
    discord_accepted = {"firing", "resolved"} <= discord_statuses
    if args.require_discord:
        assert discord_accepted, "Discord nao aceitou ambas as notificacoes de alerta e resolucao"
    result = {"status": "PASS", "started_at": start_text, "finished_at": datetime.now(timezone.utc).isoformat(), "original_pods": sorted(original), "replacement_pods": sorted(replacements), "alert_fingerprints": sorted(fingerprints), "api_recovered": True, "pagerduty_trigger_accepted": True, "pagerduty_resolve_accepted": True, "discord": "ACCEPTED" if discord_accepted else "UNVERIFIED", "pagerduty_incident_ui": "PENDING"}
    (out / "incident.json").write_text(json.dumps(result, indent=2) + "\n")
    print(json.dumps(result, indent=2))
finally:
    # Restore a failed demonstration without claiming this manual cleanup as self-healing.
    if not replacements:
        subprocess.run(["kubectl", "-n", "togglemaster", "exec", "deployment/flag-service", "--", "rm", "-f", "/tmp/inject-failure"], capture_output=True)
