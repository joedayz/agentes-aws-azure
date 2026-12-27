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

# TODO: PUT a raiPolicy named course-strict based on Microsoft.DefaultV2 that blocks Hate and Violence from Low severity, on the prompt and on the completion
echo "Complete the TODO above, then run this script again." >&2; exit 1

# TODO: PUT a second deployment gpt-5-mini-strict of the same model with properties.raiPolicyName = course-strict
echo "Complete the TODO above, then run this script again." >&2; exit 1

until [ "$(az cognitiveservices account deployment show -g "$RG" -n "$ACCOUNT" --deployment-name gpt-5-mini-strict --query properties.provisioningState -o tsv)" = "Succeeded" ]; do sleep 5; done
echo "Deployment gpt-5-mini-strict ready with policy course-strict."
