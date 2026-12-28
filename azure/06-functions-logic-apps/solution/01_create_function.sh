#!/usr/bin/env bash
# Create a storage account and a Flex Consumption Function App, publish the code and save the endpoint.
set -euo pipefail
cd "$(dirname "$0")"

for dir in . ../../01-azure-openai-foundry/solution ../../01-azure-openai-foundry/start; do
  if [ -f "$dir/.azure.env" ]; then source "$dir/.azure.env"; break; fi
done
: "${RG:?Run lesson 01 first}"
LOCATION="${LOCATION:-eastus2}"

if [ -f .func.env ]; then source .func.env; else
  SUFFIX="$(openssl rand -hex 3)"; STORAGE="agentscoursefn$SUFFIX"; FUNCAPP="agents-course-fn-$SUFFIX"
fi

# >>> SOLUTION: create a StorageV2 account with --allow-blob-public-access false and --min-tls-version TLS1_2
az storage account create -g "$RG" -n "$STORAGE" -l "$LOCATION" --sku Standard_LRS --kind StorageV2 \
  --allow-blob-public-access false --min-tls-version TLS1_2 -o none
# <<< SOLUTION

# Logs go to a workspace and Application Insights INSIDE the course resource group. Without this,
# `az functionapp create` creates "DefaultWorkspace-<subscription>-<region>" in a separate default group.
az monitor log-analytics workspace create -g "$RG" -n agents-course-logs -l "$LOCATION" --retention-time 30 -o none
az monitor app-insights component create -g "$RG" -a agents-course-insights -l "$LOCATION" \
  --workspace agents-course-logs --application-type web -o none

# >>> SOLUTION: create the Function App with --flexconsumption-location, --runtime python, --runtime-version 3.12 and --app-insights agents-course-insights
if ! az functionapp show -g "$RG" -n "$FUNCAPP" >/dev/null 2>&1; then
  az functionapp create -g "$RG" -n "$FUNCAPP" --storage-account "$STORAGE" \
    --flexconsumption-location "$LOCATION" --runtime python --runtime-version 3.12 \
    --app-insights agents-course-insights -o none
fi
# <<< SOLUTION

# >>> SOLUTION: publish the code with Core Tools (func azure functionapp publish), building dependencies remotely
(cd function_app && func azure functionapp publish "$FUNCAPP" --python --build remote)
# <<< SOLUTION

# Flex Consumption apps return their properties nested, so read the host through the generic resource API.
HOST="$(az resource show -g "$RG" -n "$FUNCAPP" --resource-type Microsoft.Web/sites --query properties.defaultHostName -o tsv)"
cat > .func.env <<ENV
STORAGE=$STORAGE
FUNCAPP=$FUNCAPP
FUNCTIONS_BASE_URL=https://$HOST/api
ENV
echo "Ready: https://$HOST/api"
