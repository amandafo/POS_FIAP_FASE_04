#!/usr/bin/env bash
# Resume an existing EKS deployment. Never creates a replacement cluster silently.
source "$(dirname "$0")/common.sh"
assert_account
aws eks describe-cluster --name togglemaster-fase04 --query cluster.status --output text
aws eks update-kubeconfig --name togglemaster-fase04 --region "$AWS_REGION" --kubeconfig "$KUBECONFIG" >/dev/null
assert_cluster
# After restarting the Academy lab, EC2 can be running before kubelets register.
deadline=$((SECONDS + 180))
nodes=$(kubectl get nodes -o name --request-timeout=15s)
while [[ -z "$nodes" ]]; do
  if (( SECONDS >= deadline )); then
    printf '%s\n' 'Nenhum no se registrou no EKS em 3 minutos. Confira o node group e o console EC2 antes de renovar os Secrets ou alterar os workloads.' >&2
    exit 1
  fi
  sleep 5
  nodes=$(kubectl get nodes -o name --request-timeout=15s)
done
kubectl wait node --all --for=condition=Ready --timeout=300s
bash scripts/aws/secrets.sh
# Credential values are read from environment when these processes start.
for service in evaluation-service analytics-service; do
  kubectl -n togglemaster rollout restart "deployment/$service"
  kubectl -n togglemaster rollout status "deployment/$service" --timeout=180s
done
bash scripts/aws/open.sh
.local/venv/bin/python scripts/aws/e2e.py
kubectl -n argocd get applications
echo 'Retomada AWS concluida. Validacao do incidente e auditoria: make aws-validate.'
