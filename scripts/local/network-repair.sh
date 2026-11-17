#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
node=togglemaster-local-control-plane
# Let the CNI restore its own rules after a restart. Never modify the Windows
# firewall or inject a permissive rule into the host network.
has_hook() {
  docker exec "$node" iptables -t nat -S POSTROUTING | grep -Fq -- '-j KIND-MASQ-AGENT'
}
if has_hook; then
  echo 'Regra de saída do Kind já está presente.'
  exit 0
fi
echo 'Aguardando restauração da saída dos pods pelo Kindnet.'
kubectl -n kube-system rollout status daemonset/kindnet --timeout=120s
for attempt in $(seq 1 15); do
  if has_hook; then echo 'Saída do Kind pronta.'; exit 0; fi
  sleep 2
done
kubectl -n kube-system rollout restart daemonset/kindnet
kubectl -n kube-system rollout status daemonset/kindnet --timeout=120s
for attempt in $(seq 1 30); do
  if has_hook; then echo 'Regra de saída restaurada pelo CNI.'; exit 0; fi
  sleep 2
done
echo 'Kindnet não restaurou a saída no prazo; verifique os logs do daemonset.' >&2
exit 1
