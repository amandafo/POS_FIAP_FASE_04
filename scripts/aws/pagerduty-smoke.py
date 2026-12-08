"""Exercise Events v2 with a unique dedup key; never log the integration key."""
import argparse
import json
from datetime import datetime, timezone
from pathlib import Path

import requests

root = Path(__file__).resolve().parents[2]
parser = argparse.ArgumentParser()
parser.add_argument("action", choices=["trigger", "resolve"])
args = parser.parse_args()
config = dict(line.strip().split("=", 1) for line in (root / ".local.env").read_text().splitlines() if line.strip() and not line.lstrip().startswith("#") and "=" in line)
key = config.get("PAGERDUTY_ROUTING_KEY", "")
if len(key) != 32:
    raise SystemExit("PAGERDUTY_ROUTING_KEY ausente ou invalida")
target = root / ".local/aws/pagerduty-smoke.json"
target.parent.mkdir(parents=True, exist_ok=True)
evidence = json.loads(target.read_text()) if target.exists() else {"dedup_key": "fase04-smoke-" + datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ"), "service_id": "PT2WNHN", "events": []}
body = {"routing_key": key, "event_action": args.action, "dedup_key": evidence["dedup_key"]}
if args.action == "trigger":
    body["payload"] = {"summary": "[TESTE FIAP] Integracao ToggleMaster fase 4", "source": "togglemaster-fase04", "severity": "warning", "custom_details": {"purpose": "Validacao da integracao; incidente de teste"}}
response = requests.post("https://events.pagerduty.com/v2/enqueue", json=body, timeout=20)
response.raise_for_status()
data = response.json()
assert data.get("status") == "success" and data.get("dedup_key") == evidence["dedup_key"], "PagerDuty nao confirmou o evento"
evidence["events"].append({"timestamp": datetime.now(timezone.utc).isoformat(), "action": args.action, "http_status": response.status_code, "accepted": True})
evidence["incident_ui_verified"] = False
target.write_text(json.dumps(evidence, indent=2) + "\n")
print(json.dumps({"action": args.action, "accepted": True, "dedup_key": evidence["dedup_key"]}))
