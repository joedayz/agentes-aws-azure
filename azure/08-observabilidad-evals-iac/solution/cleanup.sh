#!/usr/bin/env bash
# Delete the Bicep resource group and purge the soft-deleted Foundry account (frees its name and model quota).
set -euo pipefail
cd "$(dirname "$0")"
source .iac.env

az group delete -n "$RG_IAC" --yes
az cognitiveservices account purge -n "$ACCOUNT" -g "$RG_IAC" -l "$LOCATION" || true
rm -f .iac.env
echo "Deleted $RG_IAC and purged $ACCOUNT."
