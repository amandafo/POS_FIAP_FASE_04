#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
assert_account
aws eks wait cluster-active --name togglemaster-fase04 --region "$AWS_REGION"
aws eks update-kubeconfig --name togglemaster-fase04 --region "$AWS_REGION" --kubeconfig "$KUBECONFIG" >/dev/null
assert_cluster
terraform -chdir=infra-aws plan -input=false -lock-timeout=20m -no-color -var=install_platform=true -out=../.local/aws/platform.tfplan > .local/aws/plan-platform.txt
terraform -chdir=infra-aws apply -input=false -no-color ../.local/aws/platform.tfplan > .local/aws/apply-platform.log 2>&1
kubectl wait node --all --for=condition=Ready --timeout=300s
