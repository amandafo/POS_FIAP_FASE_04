#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
for cmd in docker kind kubectl terraform helm python3; do command -v "$cmd" >/dev/null || { echo "Ferramenta ausente: $cmd"; exit 1; }; done
docker info >/dev/null
# Regenerate only the host-specific mount path, preserving declared cluster settings.
python3 - <<'PY'
from pathlib import Path
import re
p=Path('local/kind.yaml')
p.write_text(re.sub(r'hostPath: .*', 'hostPath: '+str(Path('.local/git').resolve()),p.read_text()))
PY
bash scripts/local/snapshot.sh
terraform -chdir=infra-local init -input=false
terraform -chdir=infra-local apply -auto-approve -input=false
kubectl config use-context kind-togglemaster-local >/dev/null
bash scripts/local/resources.sh
bash scripts/local/secrets.sh
build_image -t togglemaster/git-http:local local/git-http
kind load docker-image --name togglemaster-local togglemaster/git-http:local
bash scripts/local/build.sh
kubectl apply -f local/git-server.yaml
kubectl -n argocd rollout status deployment/git-http --timeout=180s
bash scripts/local/snapshot.sh
kubectl apply -f local/root-application.yaml
echo 'ArgoCD agora sincroniza a configuração local. Veja: make phase4-status'
echo 'Primeiro download da stack pode levar alguns minutos. Depois execute make phase4-init e make phase4-open.'
