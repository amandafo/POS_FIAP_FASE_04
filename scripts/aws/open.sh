#!/usr/bin/env bash
source "$(dirname "$0")/common.sh"
assert_cluster
.local/venv/bin/python scripts/aws/open.py
