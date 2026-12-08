"""Live AWS acceptance: five HTTP services, SQS, DynamoDB, same distributed trace."""
import json
import subprocess
import time
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
evidence = ROOT / ".local/aws/evidence"
evidence.mkdir(parents=True, exist_ok=True)
secret = json.loads(subprocess.check_output(["aws", "secretsmanager", "get-secret-value", "--secret-id", "togglemaster/fase04/application", "--query", "SecretString", "--output", "text"], text=True))


def call(port, path, data=None):
    request = urllib.request.Request(f"http://127.0.0.1:{port}{path}", data=json.dumps(data).encode() if data is not None else None, headers={"Content-Type": "application/json", "Authorization": "Bearer " + secret["SERVICE_API_KEY"]})
    with urllib.request.urlopen(request, timeout=15) as response:
        return json.load(response), response.headers.get("X-Trace-ID")


services = {"auth-service", "flag-service", "targeting-service", "evaluation-service", "analytics-service"}
flag = "aws-fase04-" + uuid.uuid4().hex[:12]
for port in range(18001, 18006):
    assert call(port, "/health")[0]["status"] == "ok"
call(18001, "/validate")
call(18002, "/flags", {"name": flag, "is_enabled": True})
call(18003, "/rules", {"flag_name": flag, "is_enabled": True, "rules": {"type": "PERCENTAGE", "value": 100}})
decision, trace_id = call(18004, "/evaluate?user_id=aws-fase04-user&flag_name=" + flag)
assert decision["result"] is True and trace_id and trace_id != "0" * 32, decision
runtime = json.loads(subprocess.check_output(["aws", "secretsmanager", "get-secret-value", "--secret-id", "togglemaster/fase04/runtime", "--query", "SecretString", "--output", "text"], text=True))
for _ in range(45):
    data = json.loads(subprocess.check_output(["aws", "dynamodb", "scan", "--table-name", runtime["AWS_DYNAMODB_TABLE"], "--filter-expression", "flag_name = :flag", "--expression-attribute-values", json.dumps({":flag": {"S": flag}}), "--output", "json"], text=True))
    matching = data.get("Items", [])
    if matching:
        break
    time.sleep(2)
else:
    raise AssertionError("Evento nao chegou ao DynamoDB gerenciado")
assert matching[0]["trace_id"]["S"] == trace_id
names = set()
for _ in range(45):
    try:
        with urllib.request.urlopen(f"http://127.0.0.1:23200/api/traces/{trace_id}", timeout=10) as response:
            trace = json.load(response)
        names = {attr["value"]["stringValue"] for batch in trace.get("batches", []) for attr in batch.get("resource", {}).get("attributes", []) if attr["key"] == "service.name"}
        if services <= names:
            break
    except (OSError, ValueError):
        pass
    time.sleep(2)
else:
    raise AssertionError("Trace incompleto no Tempo: " + repr(names))
result = {"timestamp": datetime.now(timezone.utc).isoformat(), "status": "PASS", "environment": "aws-fase04", "flag": flag, "trace_id": trace_id, "services": sorted(names), "event": matching[0]}
(evidence / "e2e.json").write_text(json.dumps(result, indent=2) + "\n")
(evidence / "trace.json").write_text(json.dumps(trace, indent=2) + "\n")
print(json.dumps(result, indent=2))
