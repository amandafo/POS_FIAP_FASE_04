#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
assert_account
account=$(aws sts get-caller-identity --query Account --output text)
bucket="togglemaster-fase04-state-$account-$AWS_REGION"
if ! aws s3api head-bucket --bucket "$bucket" 2>/dev/null; then
  if [[ $AWS_REGION == us-east-1 ]]; then
    aws s3api create-bucket --bucket "$bucket" >/dev/null
  else
    aws s3api create-bucket --bucket "$bucket" --create-bucket-configuration "LocationConstraint=$AWS_REGION" >/dev/null
  fi
fi
aws s3api put-public-access-block --bucket "$bucket" --public-access-block-configuration BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true
aws s3api put-bucket-versioning --bucket "$bucket" --versioning-configuration Status=Enabled
aws s3api put-bucket-encryption --bucket "$bucket" --server-side-encryption-configuration '{"Rules":[{"ApplyServerSideEncryptionByDefault":{"SSEAlgorithm":"AES256"}}]}'
cat > .local/aws/backend.hcl <<EOF
bucket = "$bucket"
key = "fase-04/lab/terraform.tfstate"
region = "$AWS_REGION"
encrypt = true
use_lockfile = true
EOF
terraform -chdir=infra-aws init -input=false -backend-config="$ROOT/.local/aws/backend.hcl"
