#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
for service in auth-service evaluation-service; do (cd "$service" && go test ./...); done
python3 -m venv .local/venv
.local/venv/bin/pip -q install -r flag-service/requirements.txt -r analytics-service/requirements.txt pytest ruff
for service in flag-service targeting-service analytics-service; do (cd "$service" && "$ROOT/.local/venv/bin/pytest" -q); done
.local/venv/bin/pip -q install -r remediation/requirements.txt
(cd remediation && "$ROOT/.local/venv/bin/pytest" -q)
terraform -chdir=infra-local fmt -check
terraform -chdir=infra-local validate
kubectl kustomize local/platform > .local/rendered.yaml
python3 -m compileall -q scripts/local
for file in scripts/local/*.sh; do bash -n "$file"; done
echo 'Verificações concluídas.'
