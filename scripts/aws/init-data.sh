#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
assert_cluster
kubectl -n togglemaster delete job init-auth-db init-flag-db init-targeting-db --ignore-not-found >/dev/null
kubectl apply -k gitops/jobs/database-init
for job in init-auth-db init-flag-db init-targeting-db; do
  kubectl -n togglemaster wait --for=condition=Complete "job/$job" --timeout=180s
done
