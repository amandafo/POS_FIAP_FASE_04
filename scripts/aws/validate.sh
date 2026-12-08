#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
assert_cluster
for service in auth-service flag-service targeting-service evaluation-service analytics-service; do
  kubectl -n togglemaster rollout status "deployment/$service" --timeout=180s
done
for service in otel-collector self-healing tempo; do
  kubectl -n observability rollout status "deployment/$service" --timeout=180s
done
bash scripts/aws/open.sh
.local/venv/bin/python scripts/aws/e2e.py
.local/venv/bin/python scripts/aws/incident.py
.local/venv/bin/python scripts/aws/e2e.py
.local/venv/bin/python scripts/aws/audit.py
