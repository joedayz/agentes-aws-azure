#!/usr/bin/env bash
# Create the Foundry resource, a project, a model deployment and the data roles. Safe to run again.
set -euo pipefail
cd "$(dirname "$0")"

RG="${RG:-rg-agents-course}"
LOCATION="${LOCATION:-eastus2}"
PROJECT="${PROJECT:-support-agents}"
MODEL="${MODEL:-gpt-5-mini}"
MODEL_VERSION="${MODEL_VERSION:-2025-08-07}"

# The account name becomes a public DNS name, so it needs a random suffix. It is kept in .azure.env.
if [ -f .azure.env ]; then source .azure.env; else ACCOUNT="agentscourse$(openssl rand -hex 3)"; fi

az group create -n "$RG" -l "$LOCATION" --tags project=agents-course -o none

# >>> SOLUTION: az cognitiveservices account create with --kind AIServices, --sku S0, --custom-domain $ACCOUNT, --manage-projects true and --assign-identity
az cognitiveservices account create -n "$ACCOUNT" -g "$RG" -l "$LOCATION" \
  --kind AIServices --sku S0 --custom-domain "$ACCOUNT" \
  --manage-projects true --assign-identity --yes -o none
# <<< SOLUTION

# >>> SOLUTION: create the project (az cognitiveservices account project create) and the model deployment with --sku-name GlobalStandard
az cognitiveservices account project create -g "$RG" -n "$ACCOUNT" --project-name "$PROJECT" \
  -l "$LOCATION" --assign-identity --description "Course project" -o none
az cognitiveservices account deployment create -g "$RG" -n "$ACCOUNT" --deployment-name "$MODEL" \
  --model-name "$MODEL" --model-version "$MODEL_VERSION" --model-format OpenAI \
  --sku-name GlobalStandard --sku-capacity 50 -o none
# <<< SOLUTION

# >>> SOLUTION: give the signed-in user the data roles "Cognitive Services OpenAI User" and "Foundry User" on the account only
SCOPE="$(az cognitiveservices account show -g "$RG" -n "$ACCOUNT" --query id -o tsv)"
USER_ID="$(az ad signed-in-user show --query id -o tsv)"
for ROLE in "Cognitive Services OpenAI User" "Foundry User"; do
  az role assignment create --assignee-object-id "$USER_ID" --assignee-principal-type User \
    --role "$ROLE" --scope "$SCOPE" -o none
done
# <<< SOLUTION

ENDPOINT="$(az cognitiveservices account show -g "$RG" -n "$ACCOUNT" --query properties.endpoint -o tsv)"
cat > .azure.env <<ENV
ACCOUNT=$ACCOUNT
RG=$RG
AZURE_OPENAI_ENDPOINT=$ENDPOINT
AZURE_OPENAI_DEPLOYMENT=$MODEL
ENV
echo "Ready: $ENDPOINT (deployment $MODEL). Role assignments can take a minute to apply."
