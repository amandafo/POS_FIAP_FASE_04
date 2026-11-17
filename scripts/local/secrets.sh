#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
umask 077
# Generate local credentials once; never echo secret values.
if [[ ! -f .local/secrets.env ]]; then
  python3 - <<'PY'
import secrets
from pathlib import Path
Path('.local/secrets.env').write_text('\n'.join(k+'='+secrets.token_hex(24) for k in ['POSTGRES_PASSWORD','MASTER_KEY','WEBHOOK_TOKEN','GRAFANA_PASSWORD'])+'\n')
PY
fi
source .local/secrets.env
kubectl create namespace togglemaster --dry-run=client -o yaml | kubectl apply -f - >/dev/null
kubectl create namespace observability --dry-run=client -o yaml | kubectl apply -f - >/dev/null
tmp=$(mktemp -d .local/secrets.XXXXXX)
trap 'rm -rf "$tmp"' EXIT
printf '%s' "$POSTGRES_PASSWORD" > "$tmp/POSTGRES_PASSWORD"
printf '%s' "$MASTER_KEY" > "$tmp/MASTER_KEY"
printf '%s' 'tm_key_dev_service' > "$tmp/SERVICE_API_KEY"
for pair in AUTH:auth FLAG:flags TARGETING:targeting; do
  printf 'postgres://togglemaster:%s@postgres:5432/%s_db?sslmode=disable' "$POSTGRES_PASSWORD" "${pair#*:}" > "$tmp/${pair%:*}_DATABASE_URL"
done
kubectl -n togglemaster create secret generic local-secrets --from-file="$tmp" --dry-run=client -o yaml | kubectl apply -f - >/dev/null
rm -f "$tmp"/*
printf '%s' admin > "$tmp/admin-user"
printf '%s' "$GRAFANA_PASSWORD" > "$tmp/admin-password"
kubectl -n observability create secret generic grafana-admin --from-file="$tmp" --dry-run=client -o yaml | kubectl apply -f - >/dev/null
rm -f "$tmp"/*
printf '%s' "$WEBHOOK_TOKEN" > "$tmp/WEBHOOK_TOKEN"
printf '%s' "${PAGERDUTY_ROUTING_KEY:-}" > "$tmp/PAGERDUTY_ROUTING_KEY"
printf '%s' "${DISCORD_WEBHOOK_URL:-}" > "$tmp/DISCORD_WEBHOOK_URL"
kubectl -n observability create secret generic incident-config --from-file="$tmp" --dry-run=client -o yaml | kubectl apply -f - >/dev/null
rm -f "$tmp"/*
export NEW_RELIC_LICENSE_KEY=${NEW_RELIC_LICENSE_KEY:-}
export NEW_RELIC_OTLP_ENDPOINT=${NEW_RELIC_OTLP_ENDPOINT:-https://otlp.nr-data.net}
python3 - "$tmp/config.yaml" <<'PY'
import os,sys,json
from pathlib import Path
config={}
if os.environ['NEW_RELIC_LICENSE_KEY']:
    config={'exporters':{'otlphttp/newrelic':{'endpoint':os.environ['NEW_RELIC_OTLP_ENDPOINT'],'headers':{'api-key':os.environ['NEW_RELIC_LICENSE_KEY']}}},'service':{'pipelines':{'traces':{'exporters':['otlp/tempo','servicegraph','otlphttp/newrelic']}}}}
Path(sys.argv[1]).write_text(json.dumps(config))
PY
kubectl -n observability create secret generic apm-config --from-file="$tmp/config.yaml" --dry-run=client -o yaml | kubectl apply -f - >/dev/null
printf 'Secrets locais sincronizados (valores omitidos).\n'
