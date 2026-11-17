#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
bash scripts/local/check.sh
.local/venv/bin/pip -q install bandit
.local/venv/bin/ruff check flag-service targeting-service analytics-service remediation --exclude test_app.py
.local/venv/bin/bandit -q -r flag-service targeting-service analytics-service remediation -x '*/tests/*,*/test_app.py'
test -z "$(gofmt -l auth-service evaluation-service)"
go install github.com/securego/gosec/v2/cmd/gosec@v2.22.10
(cd auth-service && go vet ./... && "$HOME/go/bin/gosec" -quiet -severity medium -confidence medium ./...)
(cd evaluation-service && go vet ./... && "$HOME/go/bin/gosec" -quiet -severity medium -confidence medium ./...)
docker run --rm -v "$ROOT/.local/trivy-cache:/root/.cache/trivy" -v "$ROOT:/src:ro" -w /src aquasec/trivy:0.76.2 fs --skip-dirs .local --skip-dirs .git --scanners vuln --severity CRITICAL --ignore-unfixed --exit-code 1 .
bash scripts/local/build.sh
for image in $(sed -n 's/ *image: \(togglemaster\/.*\)/\1/p' local/platform/apps.yaml local/platform/remediation.yaml | sort -u); do
  docker run --rm -v "$ROOT/.local/trivy-cache:/root/.cache/trivy" -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.76.2 image --scanners vuln --severity CRITICAL --ignore-unfixed --exit-code 1 "$image"
done
bash scripts/local/snapshot.sh
kubectl -n argocd annotate application togglemaster-local argocd.argoproj.io/refresh=hard --overwrite
echo 'Pipeline aprovado. ArgoCD aplica o novo snapshot local.'
