#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
assert_cluster
if [[ -f .local.env ]]; then set -a; source .local.env; set +a; fi
bash scripts/sync-academy-k8s-credentials.sh
kubectl apply -f cloud/platform/namespaces.yaml >/dev/null
kubectl apply -f gitops/platform/external-secrets/cluster-secret-store.yaml
kubectl apply -f cloud/external-secrets.yaml
kubectl wait -n togglemaster externalsecret --all --for=condition=Ready --timeout=180s
mkdir -p .local/aws
if [[ ! -f .local/aws/secrets.env ]]; then
  python3 - <<'PY'
from pathlib import Path
import secrets
Path('.local/aws/secrets.env').write_text('\n'.join(k+'='+secrets.token_hex(24) for k in ['WEBHOOK_TOKEN','GRAFANA_PASSWORD'])+'\n')
PY
fi
source .local/aws/secrets.env
tmp=$(mktemp -d "$ROOT/.local/aws/secrets.XXXXXX")
trap 'rm -rf "$tmp"' EXIT
printf '%s' "$WEBHOOK_TOKEN" > "$tmp/WEBHOOK_TOKEN"
printf '%s' "${PAGERDUTY_ROUTING_KEY:-}" > "$tmp/PAGERDUTY_ROUTING_KEY"
printf '%s' "${DISCORD_WEBHOOK_URL:-}" > "$tmp/DISCORD_WEBHOOK_URL"
kubectl -n observability create secret generic incident-config --from-file="$tmp" --dry-run=client -o yaml | kubectl apply -f - >/dev/null
rm -f "$tmp"/*
printf '%s' admin > "$tmp/admin-user"
printf '%s' "$GRAFANA_PASSWORD" > "$tmp/admin-password"
kubectl -n observability create secret generic grafana-admin --from-file="$tmp" --dry-run=client -o yaml | kubectl apply -f - >/dev/null
rm -f "$tmp"/*
export NEW_RELIC_LICENSE_KEY=${NEW_RELIC_LICENSE_KEY:-}
export NEW_RELIC_OTLP_ENDPOINT=${NEW_RELIC_OTLP_ENDPOINT:-https://otlp.nr-data.net}
python3 - "$tmp/config.yaml" <<'PY'
import json,os,sys
from pathlib import Path
config={}
if os.environ['NEW_RELIC_LICENSE_KEY']:
    config={'exporters':{'otlphttp/newrelic':{'endpoint':os.environ['NEW_RELIC_OTLP_ENDPOINT'],'headers':{'api-key':os.environ['NEW_RELIC_LICENSE_KEY']}}},'service':{'pipelines':{'traces':{'exporters':['otlp/tempo','servicegraph','otlphttp/newrelic']}}}}
Path(sys.argv[1]).write_text(json.dumps(config))
PY
kubectl -n observability create secret generic apm-config --from-file="$tmp/config.yaml" --dry-run=client -o yaml | kubectl apply -f - >/dev/null
printf 'Secrets AWS e observabilidade sincronizados; valores omitidos.\n'
