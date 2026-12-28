#!/usr/bin/env bash
# Create the escalation Logic App (Consumption) and save its trigger URL. The URL contains a SAS signature: keep it secret.
set -euo pipefail
cd "$(dirname "$0")"

for dir in . ../../01-azure-openai-foundry/solution ../../01-azure-openai-foundry/start; do
  if [ -f "$dir/.azure.env" ]; then source "$dir/.azure.env"; break; fi
done
: "${RG:?Run lesson 01 first}"
LOCATION="${LOCATION:-eastus2}"
LOGICAPP="agents-course-escalation"

# >>> SOLUTION: az logic workflow create with --definition escalation-workflow.json (needs the CLI extension: az extension add --name logic)
az logic workflow create -g "$RG" -n "$LOGICAPP" -l "$LOCATION" --definition escalation-workflow.json --state Enabled -o none
# <<< SOLUTION

# >>> SOLUTION: get the trigger URL with POST .../workflows/<name>/triggers/manual/listCallbackUrl (az rest)
SUB="$(az account show --query id -o tsv)"
URL="$(az rest --method post --query value -o tsv --url \
  "https://management.azure.com/subscriptions/$SUB/resourceGroups/$RG/providers/Microsoft.Logic/workflows/$LOGICAPP/triggers/manual/listCallbackUrl?api-version=2019-05-01")"
# <<< SOLUTION

touch .func.env
grep -v -E '^(LOGICAPP|ESCALATION_URL)=' .func.env > .func.env.tmp || true
printf "LOGICAPP=%s\nESCALATION_URL='%s'\n" "$LOGICAPP" "$URL" >> .func.env.tmp
mv .func.env.tmp .func.env
chmod 600 .func.env
echo "Ready: Logic App $LOGICAPP (trigger URL saved in .func.env)"
