#!/usr/bin/env bash
set -euo pipefail
cd "$(dirname "$0")/../.."
mkdir -p .local/aws/evidence
for service in auth-service evaluation-service; do
  (cd "$service" && go test ./... && go vet ./...)
done
for service in flag-service targeting-service analytics-service remediation; do
  (cd "$service" && ../.local/venv/bin/pytest -q)
done
.local/venv/bin/ruff check flag-service targeting-service analytics-service remediation --exclude test_app.py
.local/venv/bin/bandit -q -r flag-service targeting-service analytics-service remediation -x '*/tests/*,*/test_app.py'
test -z "$(gofmt -l auth-service evaluation-service)"
for service in auth-service evaluation-service; do
  (cd "$service" && "$HOME/go/bin/gosec" -quiet -severity medium -confidence medium ./...)
done
scan() {
  docker run --rm --memory=2g --cpus=2 -v "$PWD/.local/trivy-cache:/root/.cache/trivy" \
    -v /var/run/docker.sock:/var/run/docker.sock -v "$PWD:/src:ro" -w /src \
    aquasec/trivy:0.76.2 "$@"
}
scan fs --skip-dirs .local --skip-dirs .git --skip-dirs infra-aws/.terraform --skip-dirs infra-local/.terraform --scanners vuln --severity CRITICAL --ignore-unfixed --exit-code 1 .
mapfile -t images < <(.local/venv/bin/python -c 'import json; print("\n".join(json.load(open(".local/aws/images.json")).values()))')
for image in "${images[@]}"; do
  scan image --scanners vuln --severity CRITICAL --ignore-unfixed --exit-code 1 "$image"
done
date -u +'%Y-%m-%dT%H:%M:%SZ' > .local/aws/evidence/security-passed.txt
.local/venv/bin/python - <<'PY'
from datetime import datetime,timezone
import json
from pathlib import Path
Path('.local/aws/evidence/security.json').write_text(json.dumps({'status':'PASS','timestamp':datetime.now(timezone.utc).isoformat(),'images':json.loads(Path('.local/aws/images.json').read_text())},indent=2)+'\n')
PY
echo 'Testes, lint, SAST e scans CRITICAL corrigiveis aprovados.'
