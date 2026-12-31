#!/usr/bin/env bash
# Build, deploy, run the 8 scenarios and destroy, in one go (chapter 32, AWS).
# The destroy runs even if the lab fails (trap), so nothing is left behind.
set -euo pipefail
cd "$(dirname "$0")"
PY="$(cd ../../../../.. && pwd)/.venv/bin/python"
cleanup() { terraform destroy -input=false -no-color -auto-approve | tail -1; rm -rf build tfplan terraform.tfstate.backup; }
trap cleanup EXIT
"$PY" build.py
terraform init -input=false -no-color > /dev/null
terraform apply -input=false -no-color -auto-approve | tail -1
(cd ../.. && PYTHONUNBUFFERED=1 "$PY" lab.py --target aws) || echo "lab exit $?"
