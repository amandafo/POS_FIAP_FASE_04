#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$ROOT"
export PATH="$HOME/.local/bin:$PATH"
source scripts/aws-academy-env.sh
export AWS_PAGER=""
export AWS_CLI_AUTO_PROMPT=off
export KUBECONFIG="$ROOT/.local/aws/kubeconfig"
mkdir -p .local/aws
umask 077

assert_account() {
  local actual
  actual=$(aws sts get-caller-identity --query Account --output text)
  [[ $actual == "${PHASE4_AWS_ACCOUNT_ID:-027841727219}" ]] || {
    printf 'Conta inesperada: %s. Nenhuma alteracao executada.\n' "$actual" >&2
    exit 1
  }
}

assert_cluster() {
  assert_account
  local actual
  actual=$(kubectl config current-context)
  [[ $actual == "arn:aws:eks:$AWS_REGION:${PHASE4_AWS_ACCOUNT_ID:-027841727219}:cluster/togglemaster-fase04" ]] || {
    printf 'Contexto Kubernetes inesperado. Nenhuma alteracao executada.\n' >&2
    exit 1
  }
}
