#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
kubectl -n togglemaster rollout status deployment/dynamodb --timeout=300s
kubectl -n togglemaster rollout status deployment/sqs --timeout=300s
# Initialize with boto3 inside the existing analytics image; no AWS credentials.
kubectl -n togglemaster delete pod data-init --ignore-not-found >/dev/null
analytics_image=$(kubectl -n togglemaster get deployment analytics-service -o jsonpath='{.spec.template.spec.containers[0].image}')
kubectl -n togglemaster run data-init --image="$analytics_image" --restart=Never --env=AWS_ACCESS_KEY_ID=local --env=AWS_SECRET_ACCESS_KEY=local --env=AWS_DEFAULT_REGION=us-east-1 --command -- python -c "$(cat scripts/local/init-data.py)"
kubectl -n togglemaster wait --for=jsonpath='{.status.phase}'=Succeeded pod/data-init --timeout=180s
kubectl -n togglemaster logs data-init
kubectl -n togglemaster delete pod data-init >/dev/null
