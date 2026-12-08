#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
assert_account
.local/venv/bin/python - <<'PY'
import json
from pathlib import Path
current=json.loads(Path('.local/aws/images.json').read_text())
checked=json.loads(Path('.local/aws/evidence/security.json').read_text())
assert checked['status']=='PASS' and checked['images']==current, 'As imagens atuais ainda nao passaram pelo gate de seguranca'
PY
registry="${PHASE4_AWS_ACCOUNT_ID:-027841727219}.dkr.ecr.$AWS_REGION.amazonaws.com"
aws ecr get-login-password | docker login --username AWS --password-stdin "$registry" >/dev/null
mapfile -t images < <(.local/venv/bin/python -c 'import json; print("\n".join(json.load(open(".local/aws/images.json")).values()))')
for image in "${images[@]}"; do
  repository=${image#*/}
  tag=${repository##*:}
  repository=${repository%:*}
  if ! aws ecr describe-images --repository-name "$repository" --image-ids "imageTag=$tag" >/dev/null 2>&1; then
    docker push "$image"
  fi
done
