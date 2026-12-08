#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
assert_account
registry="${PHASE4_AWS_ACCOUNT_ID:-027841727219}.dkr.ecr.$AWS_REGION.amazonaws.com"
aws ecr get-login-password | docker login --username AWS --password-stdin "$registry" >/dev/null
printf '{}\n' > .local/aws/images.json
for service in auth-service flag-service targeting-service evaluation-service analytics-service self-healing; do
  source_dir=$service
  [[ $service != self-healing ]] || source_dir=remediation
  tag=$(git ls-files -co --exclude-standard "$source_dir" | sort | xargs sha256sum | sha256sum | cut -c1-20)
  image="$registry/fase04/$service:$tag"
  if ! aws ecr describe-images --repository-name "fase04/$service" --image-ids "imageTag=$tag" >/dev/null 2>&1; then
    docker build --memory=2g --memory-swap=3g --cpu-period=100000 --cpu-quota=200000 -t "$image" "$source_dir"
  fi
  python3 - "$service" "$image" <<'PY'
import json,sys
from pathlib import Path
p=Path('.local/aws/images.json')
data=json.loads(p.read_text())
data[sys.argv[1]]=sys.argv[2]
p.write_text(json.dumps(data,indent=2)+'\n')
PY
done
.local/venv/bin/python scripts/aws/prepare.py
