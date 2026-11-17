#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
kubectl -n togglemaster rollout status deployment/dynamodb --timeout=300s
kubectl -n togglemaster rollout status deployment/sqs --timeout=300s
# Initialize with boto3 inside the existing analytics image; no AWS credentials.
kubectl -n togglemaster delete pod data-init --ignore-not-found >/dev/null
kubectl -n togglemaster run data-init --image="togglemaster/analytics-service:$(cat .local/analytics-tag)" --restart=Never --env=AWS_ACCESS_KEY_ID=local --env=AWS_SECRET_ACCESS_KEY=local --env=AWS_DEFAULT_REGION=us-east-1 --command -- python -c 'import boto3; d=boto3.client("dynamodb",endpoint_url="http://dynamodb:8000"); tables=d.list_tables()["TableNames"]; print("Table ready" if "ToggleMasterAnalytics" in tables else d.create_table(TableName="ToggleMasterAnalytics",KeySchema=[{"AttributeName":"event_id","KeyType":"HASH"}],AttributeDefinitions=[{"AttributeName":"event_id","AttributeType":"S"}],BillingMode="PAY_PER_REQUEST")["TableDescription"]["TableName"])'
kubectl -n togglemaster wait --for=jsonpath='{.status.phase}'=Succeeded pod/data-init --timeout=180s
kubectl -n togglemaster logs data-init
kubectl -n togglemaster delete pod data-init >/dev/null
