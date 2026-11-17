#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
for pidfile in .local/ports/*.pid; do
  [[ -f $pidfile ]] || continue
  pid=$(cat "$pidfile")
  service=$(basename "$pidfile" .pid)
  if ps -p "$pid" -o args= 2>/dev/null | grep -Fq "port-forward svc/$service "; then
    kill "$pid" 2>/dev/null || true
  fi
done
docker stop --timeout=45 togglemaster-local-control-plane
echo 'Laboratório pausado; contêiner, volumes e repositório preservados. Retome com make phase4-resume.'
