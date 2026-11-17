#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
for service in auth-service flag-service targeting-service evaluation-service analytics-service; do
  kubectl -n togglemaster rollout status "deployment/$service" --timeout=300s
done
bash scripts/local/open.sh
sleep 3
python3 scripts/local/e2e.py
python3 scripts/local/traffic.py --seconds 180 >.local/evidence/traffic.log 2>&1 &
bash scripts/local/incident.sh
python3 scripts/local/e2e.py
echo 'Fluxo integrado e incidente validados no ambiente local.'
