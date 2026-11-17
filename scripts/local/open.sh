#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
mkdir -p .local/ports
forward() {
  local ns=$1 svc=$2 ports=$3
  local pidfile=".local/ports/$svc.pid"
  if [[ -f $pidfile ]]; then
    oldpid=$(cat "$pidfile")
    if ps -p "$oldpid" -o args= 2>/dev/null | grep -Fq "port-forward svc/$svc "; then
      kill "$oldpid" 2>/dev/null || true
    fi
  fi
  nohup kubectl -n "$ns" port-forward "svc/$svc" "$ports" --address=127.0.0.1 >".local/ports/$svc.log" 2>&1 </dev/null &
  echo $! > "$pidfile"
}
forward argocd argocd-server 8080:80
forward observability monitoring-grafana 3000:80
forward observability monitoring-kube-prometheus-prometheus 9090:9090
forward observability monitoring-kube-prometheus-alertmanager 9093:9093
forward observability loki 3100:3100
forward observability tempo 3200:3200
for pair in auth:8001 flag:8002 targeting:8003 evaluation:8004 analytics:8005; do
  forward togglemaster "${pair%:*}-service" "${pair#*:}:${pair#*:}"
done
printf 'Grafana http://localhost:3000 | ArgoCD http://localhost:8080\nPrometheus :9090 | Alertmanager :9093 | APIs :8001–8005\n'
printf 'Credenciais locais: .local/secrets.env. ArgoCD: kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath="{.data.password}" | base64 -d\n'
