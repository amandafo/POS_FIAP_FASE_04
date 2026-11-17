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

# The installed Docker engine uses the classic builder, which honors these
# per-build cgroup limits. Override budgets only in the ignored .local.env.
build_image() {
  docker build --memory="${PHASE4_BUILD_MEMORY:-2g}" \
    --memory-swap="${PHASE4_BUILD_MEMORY_SWAP:-3g}" \
    --cpu-period=100000 --cpu-quota="${PHASE4_BUILD_CPU_QUOTA:-200000}" "$@"
}
