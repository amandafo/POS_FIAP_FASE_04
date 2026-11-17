"""Keep source configuration and mounted manifests consistent; roll on changes."""
import hashlib
import json
from pathlib import Path

import yaml

p=Path('local/platform/telemetry.yaml')
objects=list(yaml.safe_load_all(p.read_text()))
configs={obj['metadata']['name']:obj for obj in objects if obj['kind']=='ConfigMap'}
configs['otel-gateway']['data']['config.yaml']=Path('local/otel/gateway.yaml').read_text()
for obj in objects:
    if obj['kind'] not in ('Deployment','DaemonSet'): continue
    name=obj['metadata']['name']
    config=configs.get({'otel-collector':'otel-gateway'}.get(name,name))
    if config:
        digest=hashlib.sha256(json.dumps(config['data'],sort_keys=True).encode()).hexdigest()
        obj['spec']['template']['metadata'].setdefault('annotations',{})['checksum/config']=digest
p.write_text(yaml.safe_dump_all(objects,sort_keys=False))
p=Path('local/platform/dashboard.yaml')
obj=yaml.safe_load(p.read_text())
obj['data']['togglemaster.json']=Path('local/dashboards/togglemaster.json').read_text()
p.write_text(yaml.safe_dump(obj,sort_keys=False))
