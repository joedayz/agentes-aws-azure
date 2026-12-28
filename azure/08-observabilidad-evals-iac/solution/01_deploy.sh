#!/usr/bin/env bash
# Deploy the whole Foundry setup with Bicep into its own resource group and save the outputs.
set -euo pipefail
cd "$(dirname "$0")"

RG_IAC="${RG_IAC:-rg-agents-course-iac}"
LOCATION="${LOCATION:-eastus2}"

az group create -n "$RG_IAC" -l "$LOCATION" --tags project=agents-course -o none
export PRINCIPAL_ID="$(az ad signed-in-user show --query id -o tsv)"   # read by main.bicepparam

echo "Changes that the deployment will make:"
az deployment group what-if -g "$RG_IAC" -p infra/main.bicepparam --no-pretty-print \
  --query "changes[].[changeType,resourceId]" -o tsv | awk -F'	' '{n=split($2,p,"/providers/"); print "  " $1 "  " p[n]}'

# >>> SOLUTION: az deployment group create with the parameters file and read the outputs accountName, projectEndpoint and insightsName
OUTPUTS="$(az deployment group create -g "$RG_IAC" -n course-foundry -p infra/main.bicepparam \
  --query properties.outputs -o json)"
# <<< SOLUTION

value() { python3 -c "import json,sys;print(json.load(sys.stdin)['$1']['value'])" <<<"$OUTPUTS"; }
cat > .iac.env <<ENV
RG_IAC=$RG_IAC
ACCOUNT=$(value accountName)
FOUNDRY_PROJECT_ENDPOINT=$(value projectEndpoint)
INSIGHTS=$(value insightsName)
LOCATION=$LOCATION
ENV
echo "Ready: $(value projectEndpoint). Role assignments can take a few minutes to apply."
