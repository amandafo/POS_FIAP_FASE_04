#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
docker info >/dev/null
node=togglemaster-local-control-plane
if ! docker inspect "$node" >/dev/null 2>&1; then
  echo 'O cluster local não existe. Crie-o com make phase4-up.' >&2
  exit 1
fi
if [[ $(docker inspect --format '{{.State.Running}}' "$node") != true ]]; then
  docker start "$node" >/dev/null
fi
bash scripts/local/resources.sh
kubectl config use-context kind-togglemaster-local >/dev/null
api_ready=false
for attempt in $(seq 1 45); do
  if kubectl --request-timeout=5s get --raw=/readyz >/dev/null 2>&1; then
    api_ready=true
    break
  fi
  sleep 2
done
if [[ $api_ready != true ]]; then
  echo 'API Kubernetes não ficou pronta; confira docker logs togglemaster-local-control-plane.' >&2
  exit 1
fi
kubectl wait --for=condition=Ready node/"$node" --timeout=300s
bash scripts/local/network-repair.sh
for service in postgres redis sqs dynamodb auth-service flag-service targeting-service evaluation-service analytics-service; do
  kubectl -n togglemaster rollout status "deployment/$service" --timeout=300s
done
for service in otel-collector tempo self-healing monitoring-grafana; do
  kubectl -n observability rollout status "deployment/$service" --timeout=300s
done
bash scripts/local/init-data.sh
bash scripts/local/open.sh
for port in 8001 8002 8003 8004 8005; do
  curl --max-time 5 --retry 15 --retry-delay 1 --retry-connrefused -fsS "http://127.0.0.1:$port/health" >/dev/null
done
stamp=$(date +%Y%m%d-%H%M%S)
evidence_dir=".local/recovery/$stamp"
mkdir -p "$evidence_dir/before"
for file in e2e.json trace.json; do
  if [[ -f .local/evidence/$file ]]; then cp ".local/evidence/$file" "$evidence_dir/before/"; fi
done
python3 scripts/local/e2e.py | tee "$evidence_dir/e2e.log"
cp .local/evidence/e2e.json .local/evidence/trace.json "$evidence_dir/"
for pair in 3000:/api/health 9090:/-/ready 9093:/-/ready 3100:/ready 3200:/ready; do
  printf 'Verificando backend em localhost:%s\n' "$pair"
  curl --max-time 5 --retry 30 --retry-delay 2 --retry-connrefused -fsS "http://127.0.0.1:${pair%:*}${pair#*:}" >/dev/null
done
kubectl -n argocd annotate applications --all argocd.argoproj.io/refresh=hard --overwrite >/dev/null
kubectl -n argocd wait --for=jsonpath='{.status.sync.status}'=Synced applications --all --timeout=180s
kubectl -n argocd wait --for=jsonpath='{.status.health.status}'=Healthy applications --all --timeout=180s
kubectl -n argocd get applications -o json > "$evidence_dir/applications.json"
kubectl -n togglemaster get pods -o json > "$evidence_dir/pods.json"
docker stats --no-stream "$node" > "$evidence_dir/resources.txt"
printf 'Retomada validada. Evidências: %s\n' "$evidence_dir"
