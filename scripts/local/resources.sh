#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
node=togglemaster-local-control-plane
docker inspect "$node" >/dev/null
# Scope the limits to this laboratory, leaving the rest of WSL/Windows untouched.
docker update --cpus="${PHASE4_CLUSTER_CPUS:-4}" \
  --memory="${PHASE4_CLUSTER_MEMORY:-8g}" \
  --memory-swap="${PHASE4_CLUSTER_MEMORY_SWAP:-10g}" "$node" >/dev/null
docker inspect "$node" --format 'Limites do laboratório: CPU quota={{.HostConfig.NanoCpus}} nanocpus; RAM={{.HostConfig.Memory}} bytes; RAM+swap={{.HostConfig.MemorySwap}} bytes.'
