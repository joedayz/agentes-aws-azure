#!/usr/bin/env bash
# Create an Azure AI Search service (Free tier, Entra ID only), an embeddings deployment and the data roles.
set -euo pipefail
cd "$(dirname "$0")"

# Reuse the Foundry resource of lesson 01.
for dir in . ../../01-azure-openai-foundry/solution ../../01-azure-openai-foundry/start; do
  if [ -f "$dir/.azure.env" ]; then source "$dir/.azure.env"; break; fi
done
: "${ACCOUNT:?Run lesson 01 first}"

SKU="${SKU:-free}"   # use "basic" if a Free service already exists in the subscription (about 0.10 USD per hour)
if [ -f .search.env ]; then source .search.env; else SEARCH="agentscoursesearch$(openssl rand -hex 3)"; fi

# >>> SOLUTION: az search service create with --sku $SKU and --disable-local-auth true, trying several regions because capacity varies
if ! az search service show -g "$RG" -n "$SEARCH" >/dev/null 2>&1; then
  for LOC in centralus eastus eastus2 westus3 swedencentral northcentralus southcentralus westeurope; do
    echo "trying $LOC ..."
    if az search service create -g "$RG" -n "$SEARCH" -l "$LOC" --sku "$SKU" --disable-local-auth true -o none 2>/dev/null; then
      break
    fi
  done
fi
# <<< SOLUTION
az search service show -g "$RG" -n "$SEARCH" --query provisioningState -o tsv | grep -q succeeded

# >>> SOLUTION: deploy text-embedding-3-small (GlobalStandard) on the Foundry account
az cognitiveservices account deployment create -g "$RG" -n "$ACCOUNT" --deployment-name text-embedding-3-small \
  --model-name text-embedding-3-small --model-version 1 --model-format OpenAI \
  --sku-name GlobalStandard --sku-capacity 50 -o none
# <<< SOLUTION

# >>> SOLUTION: give the signed-in user "Search Service Contributor" (manage indexes) and "Search Index Data Contributor" (read and write documents) on the search service
SCOPE="$(az search service show -g "$RG" -n "$SEARCH" --query id -o tsv)"
USER_ID="$(az ad signed-in-user show --query id -o tsv)"
for ROLE in "Search Service Contributor" "Search Index Data Contributor"; do
  az role assignment create --assignee-object-id "$USER_ID" --assignee-principal-type User \
    --role "$ROLE" --scope "$SCOPE" -o none
done
# <<< SOLUTION

cat > .search.env <<ENV
SEARCH=$SEARCH
SEARCH_ENDPOINT=https://$SEARCH.search.windows.net
ENV
LOCATION="$(az search service show -g "$RG" -n "$SEARCH" --query location -o tsv)"
echo "Ready: https://$SEARCH.search.windows.net ($SKU, $LOCATION)."
echo "Role assignments can take a few minutes to apply."
