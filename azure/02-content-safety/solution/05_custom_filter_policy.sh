#!/usr/bin/env bash
# Create a stricter content filter policy and a second deployment that uses it. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")"

# Reuse the resource of lesson 01.
for dir in . ../../01-azure-openai-foundry/solution ../../01-azure-openai-foundry/start; do
  if [ -f "$dir/.azure.env" ]; then source "$dir/.azure.env"; break; fi
done
: "${ACCOUNT:?Run lesson 01 first}"

SUB="$(az account show --query id -o tsv)"
BASE="https://management.azure.com/subscriptions/$SUB/resourceGroups/$RG/providers/Microsoft.CognitiveServices/accounts/$ACCOUNT"
API="api-version=2024-10-01"

# >>> SOLUTION: PUT a raiPolicy named course-strict based on Microsoft.DefaultV2 that blocks Hate and Violence from Low severity, on the prompt and on the completion
FILTERS=""
for CATEGORY in Hate Violence; do
  for SOURCE in Prompt Completion; do
    FILTERS="$FILTERS{\"name\":\"$CATEGORY\",\"severityThreshold\":\"Low\",\"blocking\":true,\"enabled\":true,\"source\":\"$SOURCE\"},"
  done
done
az rest --method put --url "$BASE/raiPolicies/course-strict?$API" --body \
  "{\"properties\":{\"basePolicyName\":\"Microsoft.DefaultV2\",\"mode\":\"Blocking\",\"contentFilters\":[${FILTERS%,}]}}" -o none
# <<< SOLUTION

# >>> SOLUTION: PUT a second deployment gpt-5-mini-strict of the same model with properties.raiPolicyName = course-strict
az rest --method put --url "$BASE/deployments/gpt-5-mini-strict?$API" --body \
  '{"sku":{"name":"GlobalStandard","capacity":50},"properties":{"model":{"format":"OpenAI","name":"gpt-5-mini","version":"2025-08-07"},"raiPolicyName":"course-strict"}}' -o none
# <<< SOLUTION

until [ "$(az cognitiveservices account deployment show -g "$RG" -n "$ACCOUNT" --deployment-name gpt-5-mini-strict --query properties.provisioningState -o tsv)" = "Succeeded" ]; do sleep 5; done
echo "Deployment gpt-5-mini-strict ready with policy course-strict."
