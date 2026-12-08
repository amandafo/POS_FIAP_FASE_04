#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
terraform -chdir=infra-aws fmt -check
terraform -chdir=infra-aws validate
kubectl kustomize cloud/platform > .local/aws/rendered.yaml
kubectl kustomize cloud/argocd > .local/aws/applications.yaml
python3 -m compileall -q scripts/aws
for file in scripts/aws/*.sh; do bash -n "$file"; done
.local/venv/bin/ruff check scripts/aws
.local/venv/bin/pytest -q remediation/test_app.py
echo 'Validacao estatica AWS concluida. A execucao real e verificada em scripts/aws/validate.sh.'
