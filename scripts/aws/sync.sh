#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
assert_cluster
.local/venv/bin/python scripts/aws/prepare.py
context="$ROOT/.local/aws/git-context"
mkdir -p "$context"
export GIT_INDEX_FILE="$ROOT/.local/aws/snapshot.index"
git read-tree HEAD
git add -A
tree=$(git write-tree)
revision=$(printf 'Snapshot AWS fase 4\n' | git -c user.name='ToggleMaster AWS' -c user.email='aws@togglemaster.invalid' commit-tree "$tree")
git update-ref refs/heads/aws-gitops "$revision"
if [[ ! -d $context/fase04.git ]]; then git init --bare --initial-branch=main "$context/fase04.git" >/dev/null; fi
git push --quiet --force "$context/fase04.git" "$revision:refs/heads/main"
cp local/git-http/server.py "$context/server.py"
cat > "$context/Dockerfile" <<'EOF'
FROM python:3.11-slim
RUN apt-get update && apt-get install -y --no-install-recommends git && rm -rf /var/lib/apt/lists/*
COPY server.py /server.py
COPY fase04.git /git/fase04.git
EXPOSE 8080
CMD ["python", "/server.py"]
EOF
registry="${PHASE4_AWS_ACCOUNT_ID:-027841727219}.dkr.ecr.$AWS_REGION.amazonaws.com"
image="$registry/fase04/git-http:$revision"
docker build --memory=2g --memory-swap=3g --cpu-period=100000 --cpu-quota=200000 -t "$image" "$context"
docker run --rm --memory=2g --cpus=2 -v "$ROOT/.local/trivy-cache:/root/.cache/trivy" -v /var/run/docker.sock:/var/run/docker.sock aquasec/trivy:0.76.2 image --scanners vuln --severity CRITICAL --ignore-unfixed --exit-code 1 "$image"
aws ecr get-login-password | docker login --username AWS --password-stdin "$registry" >/dev/null
docker push "$image"
.local/venv/bin/python - "$image" <<'PY' > .local/aws/git-server.yaml
import sys,yaml
from pathlib import Path
objects=list(yaml.safe_load_all(Path('local/git-server.yaml').read_text()))
spec=objects[0]['spec']['template']['spec']
spec.pop('volumes')
spec['containers'][0].pop('volumeMounts')
spec['containers'][0]['image']=sys.argv[1]
print(yaml.safe_dump_all(objects,sort_keys=False))
PY
kubectl apply -f .local/aws/git-server.yaml
kubectl -n argocd rollout status deployment/git-http --timeout=180s
kubectl apply -f cloud/root-application.yaml
for app in fase04-aws-root monitoring loki togglemaster-aws; do
  kubectl -n argocd annotate application "$app" argocd.argoproj.io/refresh=hard --overwrite 2>/dev/null || true
done
printf 'Snapshot privado no EKS: %s\n' "$revision"
