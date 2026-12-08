"""Read-only inventory. Does not claim that read permission proves create access."""
import concurrent.futures
import datetime
import json
import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
AWS = shutil.which("aws") or str(Path.home() / ".local/bin/aws")
QUERIES = {
    "identity": ["sts", "get-caller-identity"],
    "role": ["iam", "get-role", "--role-name", "LabRole", "--query", "Role.{Arn:Arn,Trust:AssumeRolePolicyDocument}"],
    "zones": ["ec2", "describe-availability-zones", "--query", "AvailabilityZones[].{Zone:ZoneName,State:State}"],
    "clusters": ["eks", "list-clusters"],
    "versions": ["eks", "describe-cluster-versions", "--include-all", "--query", "clusterVersions[].{version:clusterVersion,status:versionStatus,end:endOfStandardSupportDate}"],
    "vpcs": ["ec2", "describe-vpcs", "--query", "Vpcs[].{Id:VpcId,Default:IsDefault,Tags:Tags}"],
    "rds": ["rds", "describe-db-instances", "--query", "DBInstances[].{Id:DBInstanceIdentifier,State:DBInstanceStatus,Class:DBInstanceClass}"],
    "redis": ["elasticache", "describe-cache-clusters", "--query", "CacheClusters[].{Id:CacheClusterId,State:CacheClusterStatus}"],
    "ecr": ["ecr", "describe-repositories", "--query", "repositories[].{Name:repositoryName,Uri:repositoryUri}"],
    "queues": ["sqs", "list-queues"],
    "dynamodb": ["dynamodb", "list-tables"],
    "secrets": ["secretsmanager", "list-secrets", "--query", "SecretList[].Name"],
    "buckets": ["s3api", "list-buckets", "--query", "Buckets[].Name"],
    "ec2_quota": ["service-quotas", "get-service-quota", "--service-code", "ec2", "--quota-code", "L-1216C47A", "--query", "Quota.{Name:QuotaName,Value:Value}"],
}


def query(item):
    name, args = item
    try:
        result = subprocess.run([AWS, *args, "--output", "json", "--no-cli-pager"], capture_output=True, text=True, timeout=90)
        return name, {"status": "PASS" if result.returncode == 0 else "FAIL", "data": json.loads(result.stdout.strip() or "null") if result.returncode == 0 else result.stderr.strip()}
    except subprocess.TimeoutExpired:
        return name, {"status": "FAIL", "data": "AWS read timed out after 90 seconds"}


def main():
    result = {"timestamp": datetime.datetime.now(datetime.timezone.utc).isoformat(), "region": os.environ.get("AWS_REGION", "us-east-1"), "read_only": True, "checks": {}}
    with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
        for name, check in pool.map(query, QUERIES.items()):
            result["checks"][name] = check
            print(name, check["status"])
    target = ROOT / ".local/aws/preflight.json"
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(json.dumps(result, indent=2) + "\n")
    print("Inventory saved:", target.relative_to(ROOT))
    return 0 if result["checks"]["identity"]["status"] == "PASS" else 1


if __name__ == "__main__":
    raise SystemExit(main())
