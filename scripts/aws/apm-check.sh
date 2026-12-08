#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
assert_account
if [[ -f .local.env ]]; then set -a; source .local.env; set +a; fi
.local/venv/bin/python scripts/aws/apm-check.py
