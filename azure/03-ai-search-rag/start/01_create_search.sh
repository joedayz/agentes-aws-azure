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

# TODO: az search service create with --sku $SKU and --disable-local-auth true, trying several regions because capacity varies
echo "Complete the TODO above, then run this script again." >&2; exit 1
az search service show -g "$RG" -n "$SEARCH" --query provisioningState -o tsv | grep -q succeeded

# TODO: deploy text-embedding-3-small (GlobalStandard) on the Foundry account
echo "Complete the TODO above, then run this script again." >&2; exit 1

# TODO: give the signed-in user "Search Service Contributor" (manage indexes) and "Search Index Data Contributor" (read and write documents) on the search service
echo "Complete the TODO above, then run this script again." >&2; exit 1

cat > .search.env <<ENV
SEARCH=$SEARCH
SEARCH_ENDPOINT=https://$SEARCH.search.windows.net
ENV
LOCATION="$(az search service show -g "$RG" -n "$SEARCH" --query location -o tsv)"
echo "Ready: https://$SEARCH.search.windows.net ($SKU, $LOCATION)."
echo "Role assignments can take a few minutes to apply."
