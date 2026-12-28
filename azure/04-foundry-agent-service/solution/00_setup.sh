#!/usr/bin/env bash
# Connect the Foundry project to the lesson 03 search service and grant the identities that the tools use.
set -euo pipefail
cd "$(dirname "$0")"

for dir in . ../../01-azure-openai-foundry/solution ../../01-azure-openai-foundry/start; do
  if [ -f "$dir/.azure.env" ]; then source "$dir/.azure.env"; break; fi
done
for dir in ../../03-ai-search-rag/solution ../../03-ai-search-rag/start; do
  if [ -f "$dir/.search.env" ]; then source "$dir/.search.env"; break; fi
done
: "${ACCOUNT:?Run lesson 01 first}"; : "${SEARCH:?Run lesson 03 first}"
PROJECT="support-agents"

SEARCH_ID="$(az search service show -g "$RG" -n "$SEARCH" --query id -o tsv)"
SEARCH_LOCATION="$(az search service show -g "$RG" -n "$SEARCH" --query location -o tsv)"
ACCOUNT_ID="$(az cognitiveservices account show -g "$RG" -n "$ACCOUNT" --query id -o tsv)"

# >>> SOLUTION: give the PROJECT managed identity "Search Index Data Contributor" and "Search Service Contributor" on the search service (the agent tool uses it)
PROJECT_MI="$(az cognitiveservices account project show -g "$RG" -n "$ACCOUNT" --project-name "$PROJECT" --query identity.principalId -o tsv)"
for ROLE in "Search Index Data Contributor" "Search Service Contributor"; do
  az role assignment create --assignee-object-id "$PROJECT_MI" --assignee-principal-type ServicePrincipal \
    --role "$ROLE" --scope "$SEARCH_ID" -o none
done
# <<< SOLUTION

# >>> SOLUTION: turn on the search service managed identity and give it "Cognitive Services OpenAI User" on the Foundry account (the index vectorizer uses it)
az search service update -g "$RG" -n "$SEARCH" --identity-type SystemAssigned -o none
SEARCH_MI="$(az search service show -g "$RG" -n "$SEARCH" --query identity.principalId -o tsv)"
az role assignment create --assignee-object-id "$SEARCH_MI" --assignee-principal-type ServicePrincipal \
  --role "Cognitive Services OpenAI User" --scope "$ACCOUNT_ID" -o none
# <<< SOLUTION

# >>> SOLUTION: create the project connection "course-search" of type CognitiveSearch with authType AAD
cat > /tmp/course-search-connection.json <<JSON
{
  "name": "course-search",
  "type": "CognitiveSearch",
  "target": "https://$SEARCH.search.windows.net",
  "authType": "AAD",
  "isSharedToAll": true,
  "metadata": {"ApiType": "Azure", "ResourceId": "$SEARCH_ID", "location": "$SEARCH_LOCATION"}
}
JSON
az cognitiveservices account project connection create -g "$RG" -n "$ACCOUNT" --project-name "$PROJECT" \
  --connection-name course-search --file /tmp/course-search-connection.json -o none
rm -f /tmp/course-search-connection.json
# <<< SOLUTION

echo "Project connected to $SEARCH. Re-run lesson 03 02_create_index.py so the index gets its vectorizer."
echo "Role assignments can take a few minutes to apply."
