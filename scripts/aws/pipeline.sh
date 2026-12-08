#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
assert_cluster
bash scripts/aws/check.sh
bash scripts/aws/build.sh
bash scripts/aws/security.sh
bash scripts/aws/push.sh
bash scripts/aws/secrets.sh
bash scripts/aws/sync.sh
echo 'CI local aprovada; ArgoCD reconcilia o snapshot privado no EKS.'
