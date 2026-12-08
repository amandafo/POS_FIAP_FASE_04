"""Read back the current AWS trace from New Relic; missing access is PENDING."""
import json
import os
import re
import urllib.request
from datetime import datetime, timezone
from pathlib import Path

root = Path(__file__).resolve().parents[2]
out = root / ".local/aws/evidence/apm.json"
result = {"timestamp": datetime.now(timezone.utc).isoformat(), "status": "PENDING", "detail": "Necessarios NEW_RELIC_ACCOUNT_ID e NEW_RELIC_USER_API_KEY de consulta, ou verificacao visual do APM"}
if os.getenv("NEW_RELIC_ACCOUNT_ID") and os.getenv("NEW_RELIC_USER_API_KEY"):
    try:
        trace_id = json.loads((out.parent / "e2e.json").read_text())["trace_id"]
        assert re.fullmatch("[0-9a-f]{32}", trace_id)
        account = int(os.environ["NEW_RELIC_ACCOUNT_ID"])
        nrql = f"SELECT uniques(`service.name`) AS services FROM Span WHERE `trace.id` = '{trace_id}' SINCE 1 hour ago"
        query = "{actor{account(id:" + str(account) + "){nrql(query:" + json.dumps(nrql) + "){results}}}}"
        request = urllib.request.Request(os.getenv("NEW_RELIC_GRAPHQL_ENDPOINT", "https://api.newrelic.com/graphql"), data=json.dumps({"query": query}).encode(), headers={"Content-Type": "application/json", "API-Key": os.environ["NEW_RELIC_USER_API_KEY"]})
        with urllib.request.urlopen(request, timeout=30) as response:
            data = json.load(response)
        assert not data.get("errors"), "Erro na consulta NerdGraph"
        services = data["data"]["actor"]["account"]["nrql"]["results"][0]["services"]
        assert {"auth-service", "flag-service", "targeting-service", "evaluation-service", "analytics-service"} <= set(services), "Trace incompleto no New Relic"
        result.update(status="PASS", detail="Trace AWS dos cinco servicos consultado no New Relic", trace_id=trace_id, services=sorted(services))
    except Exception as exc:
        result.update(status="FAIL", detail=type(exc).__name__ + "; conferir a configuracao sem expor chaves")
out.parent.mkdir(parents=True, exist_ok=True)
out.write_text(json.dumps(result, indent=2) + "\n")
print(json.dumps(result))
raise SystemExit(0 if result["status"] == "PASS" else 2 if result["status"] == "PENDING" else 1)
