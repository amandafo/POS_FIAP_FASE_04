#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
mkdir -p .local/evidence
original=$(kubectl -n togglemaster get pod -l app=flag-service -o jsonpath='{.items[0].metadata.uid}')
kubectl -n togglemaster exec deployment/flag-service -- touch /tmp/inject-failure
echo 'Falha injetada. Gerando tráfego por até 4 minutos; aguardando alerta e reinício automático.'
for attempt in $(seq 1 120); do
  curl -s -o /dev/null -H 'Authorization: Bearer tm_key_dev_service' http://localhost:8002/flags || true
  alerts=$(curl --max-time 3 -fsS http://localhost:9093/api/v2/alerts || printf '[]')
  if printf '%s' "$alerts" | jq -e 'any(.[]; .labels.alertname == "ToggleMasterHighErrorRate" and .status.state == "active")' >/dev/null; then
    printf '%s' "$alerts" > .local/evidence/alert-firing.json
  fi
  current=$(kubectl -n togglemaster get pod -l app=flag-service --field-selector=status.phase=Running -o jsonpath='{.items[0].metadata.uid}' 2>/dev/null || true)
  if [[ -n $current && $current != "$original" ]]; then break; fi
  sleep 2
done
kubectl -n observability logs deployment/self-healing --since=5m > .local/evidence/self-healing.log
if [[ -z $current || $current == "$original" ]]; then echo 'Falha: automação não substituiu o pod. Consulte alertas e logs.'; exit 1; fi
kubectl -n togglemaster rollout status deployment/flag-service --timeout=120s
# A port-forward connected to the previous pod must be reopened.
if [[ -f .local/ports/flag-service.pid ]]; then kill "$(cat .local/ports/flag-service.pid)" 2>/dev/null || true; fi
bash scripts/local/open.sh
sleep 3
curl -fsS -H 'Authorization: Bearer tm_key_dev_service' http://localhost:8002/flags >/dev/null
grep '"event": "rollout_restart"' .local/evidence/self-healing.log
printf 'Incidente local validado: pod %s -> %s; API recuperada.\n' "$original" "$current" | tee .local/evidence/incident.txt
echo 'O alerta pode demorar cerca de 2 minutos para resolver após a recuperação.'
