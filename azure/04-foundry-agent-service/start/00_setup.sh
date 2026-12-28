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

# TODO: give the PROJECT managed identity "Search Index Data Contributor" and "Search Service Contributor" on the search service (the agent tool uses it)
echo "Complete the TODO above, then run this script again." >&2; exit 1

# TODO: turn on the search service managed identity and give it "Cognitive Services OpenAI User" on the Foundry account (the index vectorizer uses it)
echo "Complete the TODO above, then run this script again." >&2; exit 1

# TODO: create the project connection "course-search" of type CognitiveSearch with authType AAD
echo "Complete the TODO above, then run this script again." >&2; exit 1

echo "Project connected to $SEARCH. Re-run lesson 03 02_create_index.py so the index gets its vectorizer."
echo "Role assignments can take a few minutes to apply."
