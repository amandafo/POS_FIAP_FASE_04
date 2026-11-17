#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
for pidfile in .local/ports/*.pid; do
  [[ -f $pidfile ]] || continue
  kill "$(cat "$pidfile")" 2>/dev/null || true
done
echo 'Removendo o cluster local e seus volumes. Nenhum recurso AWS é acessado.'
terraform -chdir=infra-local destroy
