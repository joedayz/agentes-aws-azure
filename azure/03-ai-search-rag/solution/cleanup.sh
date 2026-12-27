#!/usr/bin/env bash
# Delete the search service and the embeddings deployment. The Foundry resource of lesson 01 stays.
set -euo pipefail
cd "$(dirname "$0")"

for dir in . ../../01-azure-openai-foundry/solution ../../01-azure-openai-foundry/start; do
  if [ -f "$dir/.azure.env" ]; then source "$dir/.azure.env"; break; fi
done
: "${ACCOUNT:?Run lesson 01 first}"
source .search.env

az search service delete -g "$RG" -n "$SEARCH" --yes && echo "deleted: search service $SEARCH"
az cognitiveservices account deployment delete -g "$RG" -n "$ACCOUNT" --deployment-name text-embedding-3-small \
  && echo "deleted: deployment text-embedding-3-small"
rm -f .search.env
