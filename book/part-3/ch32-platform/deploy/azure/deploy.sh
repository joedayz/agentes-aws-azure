#!/usr/bin/env bash
# Deploy the platform to Azure (chapter 32). Delete everything with: az group delete -n rg-joedayz-platform --yes
#   1. main.bicep: Foundry (gpt-5-mini, text-embedding-3-small), Cosmos DB serverless, Key Vault, App Insights, storage
#   2. calibrate.py: abstention threshold for the Azure embedding model, handbook embeddings for the package
#   3. Function App (Flex Consumption, Python 3.12, system identity) + roles.bicep + app settings
#   4. Remote build and publish
set -euo pipefail
cd "$(dirname "$0")"
RG="${RG:-rg-joedayz-platform}"
LOCATION="${LOCATION:-eastus2}"
PY="${PY:-$(cd ../../../../.. && pwd)/.venv/bin/python}"

if [ ! -f outputs.json ]; then
  az group create -n "$RG" -l "$LOCATION" --tags project=agentes-aws-azure chapter=32 lifecycle=lab-destroy-after -o none
  umask 077; openssl rand -hex 32 > .token-key; umask 022
  az deployment group create -g "$RG" -n main -f main.bicep \
    -p principalId="$(az ad signed-in-user show --query id -o tsv)" tokenKey="$(cat .token-key)" -o none
  az deployment group show -g "$RG" -n main --query properties.outputs -o json > outputs.json
fi
out() { "$PY" -c "import json; print(json.load(open('outputs.json'))['$1']['value'])"; }
[ -f embeddings-azure.json ] || (cd ../.. && "$PY" deploy/azure/calibrate.py)

APP="$(out name)-fn"
if ! az functionapp show -g "$RG" -n "$APP" -o none 2>/dev/null; then
  az functionapp create -g "$RG" -n "$APP" --storage-account "$(out storageName)" --flexconsumption-location "$LOCATION" \
    --runtime python --runtime-version 3.12 --app-insights "$(out insightsName)" --instance-memory 512 -o none
fi
PRINCIPAL="$(az functionapp identity assign -g "$RG" -n "$APP" --query principalId -o tsv)"
az deployment group create -g "$RG" -n roles -f roles.bicep -p functionPrincipalId="$PRINCIPAL" \
  aiName="$(out aiName)" cosmosName="$(out cosmosName)" vaultName="$(out vaultName)" -o none
az functionapp config appsettings set -g "$RG" -n "$APP" -o none --settings \
  AI_ENDPOINT="$(out aiEndpoint)" CHAT_DEPLOYMENT="$(out chatDeployment)" EMBED_DEPLOYMENT="$(out embeddingDeployment)" \
  COSMOS_ENDPOINT="$(out cosmosEndpoint)" MIN_COSINE="$(out minCosine)" CHAOS=1 VERSION=1.0.0 \
  TOKEN_KEY="@Microsoft.KeyVault(SecretUri=$(out secretUri))"

# Stage the package: function_app.py + agentlab + app + data; dependencies are built remotely (Linux)
rm -rf build && mkdir -p build
cp function_app/function_app.py function_app/host.json function_app/requirements.txt build/
rsync -a --exclude __pycache__ ../../../../agentlab build/
rsync -a --exclude __pycache__ --exclude local.py --exclude stores_local.py --exclude stores_dynamodb.py \
  --exclude aws_handler.py ../../app build/
mkdir -p build/data && cp ../../../../data/{policy.json,orders.json,order_owners.json,prices.json} build/data/
cp -r ../../../../data/docs build/data/docs
cp embeddings-azure.json build/app/kb/embeddings-azure.json
(cd build && func azure functionapp publish "$APP" --python --build remote)
echo "url: https://$(az functionapp show -g "$RG" -n "$APP" --query properties.defaultHostName -o tsv)/api"
