#!/usr/bin/env bash
# Deploy the Azure capstone: Bicep, Function App code and the search index.
set -euo pipefail
cd "$(dirname "$0")"
export PATH="$HOME/.local/bin:$PATH"   # Azure Functions Core Tools (func)

RG="${RG:-rg-agents-capstone}"
LOCATION="${LOCATION:-eastus2}"
PYTHON="${PYTHON:-$(cd ../.. && pwd)/.venv/bin/python}"

az group create -n "$RG" -l "$LOCATION" --tags project=agents-course-capstone -o none
export PRINCIPAL_ID="$(az ad signed-in-user show --query id -o tsv)"
OUT="$(az deployment group create -g "$RG" -n capstone -p infra/main.bicepparam --query properties.outputs -o json)"
value() { python3 -c "import json,sys;print(json.load(sys.stdin)['$1']['value'])" <<<"$OUT"; }

cat > .capstone.env <<ENV
RG=$RG
LOCATION=$LOCATION
ACCOUNT=$(value accountName)
OPENAI_ENDPOINT=$(value openAiEndpoint)
FOUNDRY_PROJECT_ENDPOINT=$(value projectEndpoint)
SEARCH_ENDPOINT=$(value searchEndpoint)
FUNCTION_APP=$(value functionAppName)
FUNCTIONS_BASE_URL=$(value functionBaseUrl)
INSIGHTS=$(value insightsName)
ENV

cp ../shared/orders.json function_app/orders.json
(cd function_app && func azure functionapp publish "$(value functionAppName)" --python --build remote)

echo "Waiting for role assignments to apply..."; sleep 60
(cd agent && "$PYTHON" create_index.py)
echo "Ready. Try: cd agent && $PYTHON chat.py --demo"
