#!/usr/bin/env bash
# Delete everything this lesson created. The Foundry resource of lesson 01 stays.
set -euo pipefail
cd "$(dirname "$0")"

for dir in . ../../01-azure-openai-foundry/solution ../../01-azure-openai-foundry/start; do
  if [ -f "$dir/.azure.env" ]; then source "$dir/.azure.env"; break; fi
done
: "${RG:?Run lesson 01 first}"
[ -f .func.env ] && source .func.env

delete() { "$@" 2>/dev/null && echo "deleted: ${*: -1}" || echo "skip: ${*: -1}"; }

[ -n "${FUNCAPP:-}" ] && delete az functionapp delete -g "$RG" -n "$FUNCAPP"
[ -n "${STORAGE:-}" ] && delete az storage account delete -g "$RG" --yes -n "$STORAGE"
delete az logic workflow delete -g "$RG" --yes -n agents-course-escalation
delete az monitor app-insights component delete -g "$RG" -a agents-course-insights
delete az monitor log-analytics workspace delete -g "$RG" --yes --force -n agents-course-logs

# Leftovers created automatically by `az functionapp create`: the Flex plan and the Smart Detection alert objects.
# Read one id per line: some names contain spaces ("Application Insights Smart Detection").
az resource list -g "$RG" -o tsv --query \
  "[?type=='Microsoft.Web/serverFarms' || type=='microsoft.alertsmanagement/smartDetectorAlertRules' || type=='microsoft.insights/actiongroups'].id" |
while IFS= read -r ID; do
  az resource delete --ids "$ID" -o none && echo "deleted: ${ID##*/}"
done
rm -f .func.env
