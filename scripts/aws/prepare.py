"""Render cloud manifests from the reviewed bases, without any secret values."""
import json
import os
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
os.chdir(ROOT)
cloud = ROOT / "cloud"
platform = cloud / "platform"
platform.mkdir(parents=True, exist_ok=True)
(cloud / "helm").mkdir(exist_ok=True)
(cloud / "argocd").mkdir(exist_ok=True)
images_file = ROOT / ".local/aws/images.json"
images = json.loads(images_file.read_text()) if images_file.exists() else {}


def save(path, objects):
    path.write_text(yaml.safe_dump_all(objects, sort_keys=False))


services = ["auth-service", "flag-service", "targeting-service", "evaluation-service", "analytics-service"]
apps = []
for service in services:
    for kind in ("deployment", "service"):
        obj = yaml.safe_load(Path(f"gitops/apps/{service}/{kind}.yaml").read_text())
        if kind == "service" and service == "evaluation-service":
            # The Phase 3 base exposes a public LB. This lab uses loopback forwarding.
            obj["spec"]["type"] = "ClusterIP"
            obj["metadata"].pop("annotations", None)
            obj["spec"]["ports"][0]["port"] = 8004
        if kind == "deployment":
            obj["spec"]["replicas"] = 1
            container = obj["spec"]["template"]["spec"]["containers"][0]
            container["image"] = images.get(service, f"AWS_ECR_NOT_CONFIGURED/{service}:bootstrap")
            container["env"].extend([
                {"name": "OTEL_SERVICE_NAME", "value": service},
                {"name": "OTEL_EXPORTER_OTLP_ENDPOINT", "value": "http://otel-collector.observability:4318"},
                {"name": "OTEL_EXPORTER_OTLP_PROTOCOL", "value": "http/protobuf"},
                {"name": "OTEL_RESOURCE_ATTRIBUTES", "value": "service.namespace=togglemaster,deployment.environment.name=aws-fase04"},
            ])
            if service == "flag-service":
                container["env"].append({"name": "ENABLE_FAULT_INJECTION", "value": "true"})
            container["resources"]["limits"]["memory"] = "512Mi"
        apps.append(obj)
save(platform / "apps.yaml", apps)
for filename in ("namespaces.yaml", "telemetry.yaml", "remediation.yaml", "dashboard.yaml", "hpa.yaml"):
    objects = list(yaml.safe_load_all(Path("local/platform", filename).read_text()))
    if filename == "remediation.yaml":
        for obj in objects:
            if obj["kind"] == "Deployment":
                container = obj["spec"]["template"]["spec"]["containers"][0]
                container["image"] = images.get("self-healing", "AWS_ECR_NOT_CONFIGURED/self-healing:bootstrap")
                container["env"] = [{"name": "INCIDENT_SOURCE", "value": "togglemaster-aws-fase04"}]
    save(platform / filename, objects)
save(platform / "kustomization.yaml", [{"apiVersion": "kustomize.config.k8s.io/v1beta1", "kind": "Kustomization", "resources": ["namespaces.yaml", "apps.yaml", "telemetry.yaml", "remediation.yaml", "dashboard.yaml", "hpa.yaml"]}])
for filename in ("prometheus-values.yaml", "loki-values.yaml"):
    obj = yaml.safe_load(Path("local/helm", filename).read_text())
    # Laboratory storage is explicitly ephemeral; real managed data stays in RDS/DynamoDB.
    if filename == "prometheus-values.yaml":
        obj["alertmanager"]["config"]["route"]["receiver"] = "aws-responder"
        obj["alertmanager"]["config"]["receivers"][1]["name"] = "aws-responder"
    save(cloud / "helm" / filename, [obj])
applications = list(yaml.safe_load_all(Path("local/argocd/applications.yaml").read_text()))
for obj in applications:
    if obj["metadata"]["name"] == "togglemaster-local":
        obj["metadata"]["name"] = "togglemaster-aws"
        obj["spec"]["ignoreDifferences"] = [
            {"group": "apps", "kind": "Deployment", "name": "flag-service", "namespace": "togglemaster", "jsonPointers": ["/spec/template/metadata/annotations/togglemaster~1self-healing-at"]},
            {"group": "apps", "kind": "Deployment", "name": "evaluation-service", "namespace": "togglemaster", "jsonPointers": ["/spec/replicas"]},
        ]
        obj["spec"]["syncPolicy"]["syncOptions"].append("RespectIgnoreDifferences=true")
    for source in obj["spec"].get("sources", []):
        if source.get("path") == "local/platform":
            source["path"] = "cloud/platform"
        helm = source.get("helm", {})
        if "valueFiles" in helm:
            helm["valueFiles"] = [value.replace("/local/", "/cloud/") for value in helm["valueFiles"]]
save(cloud / "argocd/applications.yaml", applications)
save(cloud / "argocd/kustomization.yaml", [{"apiVersion": "kustomize.config.k8s.io/v1beta1", "kind": "Kustomization", "resources": ["applications.yaml"]}])
root_app = yaml.safe_load(Path("local/root-application.yaml").read_text())
root_app["metadata"]["name"] = "fase04-aws-root"
root_app["spec"]["sources"][0]["path"] = "cloud/argocd"
save(cloud / "root-application.yaml", [root_app])
external = list(yaml.safe_load_all(Path("gitops/platform/external-secrets/application-secrets.yaml").read_text().replace("togglemaster/homolog", "togglemaster/fase04")))
save(cloud / "external-secrets.yaml", external)
print("Manifestos AWS preparados sem endpoints de emuladores locais.")
