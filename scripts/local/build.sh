#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
for service in auth-service flag-service targeting-service evaluation-service analytics-service; do
  tag=$(git ls-files -co --exclude-standard "$service" | sort | xargs sha256sum | sha256sum | cut -c1-20)
  docker build -t "togglemaster/$service:$tag" "$service"
  kind load docker-image --name togglemaster-local "togglemaster/$service:$tag"
  python3 - "$service" "$tag" <<'PY'
from pathlib import Path
import sys,re
p=Path('local/platform/apps.yaml')
p.write_text(re.sub(r'image: togglemaster/'+sys.argv[1]+r':[^\s]+','image: togglemaster/'+sys.argv[1]+':'+sys.argv[2],p.read_text()))
PY
  if [[ $service == analytics-service ]]; then printf '%s' "$tag" > .local/analytics-tag; fi
done
tag=$(git ls-files -co --exclude-standard remediation | sort | xargs sha256sum | sha256sum | cut -c1-20)
docker build -t "togglemaster/self-healing:$tag" remediation
kind load docker-image --name togglemaster-local "togglemaster/self-healing:$tag"
sed -i "s|image: togglemaster/self-healing:.*|image: togglemaster/self-healing:$tag|" local/platform/remediation.yaml
