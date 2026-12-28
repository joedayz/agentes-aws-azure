#!/usr/bin/env bash
# Delete the Azure capstone resource group and purge the soft-deleted Foundry account.
set -euo pipefail
cd "$(dirname "$0")"
source .capstone.env
az group delete -n "$RG" --yes
az cognitiveservices account purge -n "$ACCOUNT" -g "$RG" -l "$LOCATION" || true
rm -f .capstone.env function_app/orders.json
echo "Deleted $RG and purged $ACCOUNT."
