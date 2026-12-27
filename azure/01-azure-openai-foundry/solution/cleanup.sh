#!/usr/bin/env bash
# Delete the whole resource group, then purge the soft-deleted Foundry account so its name and quota are freed.
set -euo pipefail
cd "$(dirname "$0")"
source .azure.env
LOCATION="${LOCATION:-eastus2}"

az group delete -n "$RG" --yes
az cognitiveservices account purge -n "$ACCOUNT" -g "$RG" -l "$LOCATION" || true
rm -f .azure.env
echo "Deleted $RG and purged $ACCOUNT."
