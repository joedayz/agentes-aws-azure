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

# TODO: az logic workflow create with --definition escalation-workflow.json (needs the CLI extension: az extension add --name logic)
echo "Complete the TODO above, then run this script again." >&2; exit 1

# TODO: get the trigger URL with POST .../workflows/<name>/triggers/manual/listCallbackUrl (az rest)
echo "Complete the TODO above, then run this script again." >&2; exit 1

touch .func.env
grep -v -E '^(LOGICAPP|ESCALATION_URL)=' .func.env > .func.env.tmp || true
printf "LOGICAPP=%s\nESCALATION_URL='%s'\n" "$LOGICAPP" "$URL" >> .func.env.tmp
mv .func.env.tmp .func.env
chmod 600 .func.env
echo "Ready: Logic App $LOGICAPP (trigger URL saved in .func.env)"
