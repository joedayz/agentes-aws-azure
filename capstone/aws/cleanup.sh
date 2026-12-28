#!/usr/bin/env bash
# Destroy every AWS capstone resource.
set -euo pipefail
cd "$(dirname "$0")/infra"
terraform destroy -input=false -auto-approve
rm -rf build tfplan
