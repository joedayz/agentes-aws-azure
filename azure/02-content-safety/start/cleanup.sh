#!/usr/bin/env bash
# Delete the strict deployment and the custom policy. The Foundry resource of lesson 01 is NOT touched.
set -euo pipefail
cd "$(dirname "$0")"

for dir in . ../../01-azure-openai-foundry/solution ../../01-azure-openai-foundry/start; do
  if [ -f "$dir/.azure.env" ]; then source "$dir/.azure.env"; break; fi
done
: "${ACCOUNT:?Run lesson 01 first}"

SUB="$(az account show --query id -o tsv)"
BASE="https://management.azure.com/subscriptions/$SUB/resourceGroups/$RG/providers/Microsoft.CognitiveServices/accounts/$ACCOUNT"

# The deployment must go first: a policy that is in use cannot be deleted.
az cognitiveservices account deployment delete -g "$RG" -n "$ACCOUNT" --deployment-name gpt-5-mini-strict 2>/dev/null \
  && echo "deleted: deployment gpt-5-mini-strict" || echo "skip: deployment not found"
az rest --method delete --url "$BASE/raiPolicies/course-strict?api-version=2024-10-01" -o none 2>/dev/null \
  && echo "deleted: policy course-strict" || echo "skip: policy not found"
