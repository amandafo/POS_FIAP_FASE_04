#!/usr/bin/env bash
set -euo pipefail
ROOT=$(cd "$(dirname "${BASH_SOURCE[0]}")/../.." && pwd)
cd "$ROOT"
export KUBECONFIG="${KUBECONFIG:-$HOME/.kube/config}"
if [[ -f .local.env ]]; then
  set -a
  source .local.env
  set +a
fi
mkdir -p .local/evidence .local/git
export PYTHONUNBUFFERED=1
