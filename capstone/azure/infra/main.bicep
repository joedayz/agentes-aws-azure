// Azure capstone: Foundry (chat + embeddings), AI Search, a Flex Consumption Function App and observability.
// Every data plane call uses Entra ID: keys are off on Foundry, AI Search and Storage.

param location string = resourceGroup().location

@description('AI Search region. Free tier capacity varies by region.')
param searchLocation string = 'centralus'

@description('free (one per subscription) or basic.')
@allowed(['free', 'basic'])
param searchSku string = 'free'

@description('Object id of the user that runs the agent.')
param principalId string

param chatModel string = 'gpt-5-mini'
param chatModelVersion string = '2025-08-07'
param embeddingModel string = 'text-embedding-3-small'
param embeddingModelVersion string = '1'

var suffix = uniqueString(resourceGroup().id)
var tags = { project: 'agents-course-capstone', managedBy: 'bicep' }
var role = {
  foundryUser: '53ca6127-db72-4b80-b1b0-d745d6d5456d'
  openAiUser: '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'
  searchIndexDataContributor: '8ebe5a00-799e-43f5-93ac-243d3dce84a7'
  searchServiceContributor: '7ca78c08-252a-4471-8644-bb5ff32d4ba0'
  storageBlobDataOwner: 'b7e6dc6d-f1e8-4753-8033-0f276bb0955b'
}

// ---------- Observability ----------

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: 'capstone-logs-${suffix}'
  location: location
  tags: tags
  properties: { sku: { name: 'PerGB2018' }, retentionInDays: 30 }
}

resource insights 'Microsoft.Insights/components@2020-02-02' = {
  name: 'capstone-insights-${suffix}'
  location: location
  tags: tags
  kind: 'web'
  properties: { Application_Type: 'web', WorkspaceResourceId: logs.id }
}

// ---------- Foundry: chat model, embeddings and Content Safety on one account ----------

resource account 'Microsoft.CognitiveServices/accounts@2026-11-01' = {
  name: 'capstone${suffix}'
  location: location
  tags: tags
  kind: 'AIServices'
  sku: { name: 'S0' }
  identity: { type: 'SystemAssigned' }
  properties: {
    customSubDomainName: 'capstone${suffix}'
    allowProjectManagement: true
    disableLocalAuth: true
    publicNetworkAccess: 'Enabled'
  }
}

resource project 'Microsoft.CognitiveServices/accounts/projects@2026-11-01' = {
  parent: account
  name: 'support-agents'
  location: location
  tags: tags
  identity: { type: 'SystemAssigned' }
  properties: {}
}

// The account accepts one write at a time, so the deployments are chained.
resource chat 'Microsoft.CognitiveServices/accounts/deployments@2026-11-01' = {
  parent: account
  name: chatModel
  sku: { name: 'GlobalStandard', capacity: 50 }
  properties: { model: { format: 'OpenAI', name: chatModel, version: chatModelVersion } }
  dependsOn: [project]
}

resource embeddings 'Microsoft.CognitiveServices/accounts/deployments@2026-11-01' = {
  parent: account
  name: embeddingModel
  sku: { name: 'GlobalStandard', capacity: 50 }
  properties: { model: { format: 'OpenAI', name: embeddingModel, version: embeddingModelVersion } }
  dependsOn: [chat]
}

// ---------- AI Search ----------

resource search 'Microsoft.Search/searchServices@2025-05-01' = {
  name: 'capstone-search-${suffix}'
  location: searchLocation
  tags: tags
  sku: { name: searchSku }
  identity: { type: 'SystemAssigned' } // used by the index vectorizer to call the embeddings deployment
  properties: {
    disableLocalAuth: true
    replicaCount: 1
    partitionCount: 1
  }
}

// ---------- Function App (Flex Consumption) with identity-based storage ----------

resource storage 'Microsoft.Storage/storageAccounts@2024-01-01' = {
  name: 'capstonefn${take(suffix, 10)}'
  location: location
  tags: tags
  kind: 'StorageV2'
  sku: { name: 'Standard_LRS' }
  properties: {
    allowBlobPublicAccess: false
    allowSharedKeyAccess: false // the Function App reaches it with its managed identity
    minimumTlsVersion: 'TLS1_2'
  }
}

resource blobService 'Microsoft.Storage/storageAccounts/blobServices@2024-01-01' = {
  parent: storage
  name: 'default'
}

resource packages 'Microsoft.Storage/storageAccounts/blobServices/containers@2024-01-01' = {
  parent: blobService
  name: 'deployment-package'
}

resource plan 'Microsoft.Web/serverfarms@2024-04-01' = {
  name: 'capstone-plan-${suffix}'
  location: location
  tags: tags
  kind: 'functionapp'
  sku: { tier: 'FlexConsumption', name: 'FC1' }
  properties: { reserved: true }
}

resource functionApp 'Microsoft.Web/sites@2024-04-01' = {
  name: 'capstone-fn-${suffix}'
  location: location
  tags: tags
  kind: 'functionapp,linux'
  identity: { type: 'SystemAssigned' }
  properties: {
    serverFarmId: plan.id
    httpsOnly: true
    siteConfig: {
      minTlsVersion: '1.2'
      appSettings: [
        { name: 'AzureWebJobsStorage__accountName', value: storage.name }
        { name: 'AzureWebJobsStorage__credential', value: 'managedidentity' }
        { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: insights.properties.ConnectionString }
      ]
    }
    functionAppConfig: {
      deployment: {
        storage: {
          type: 'blobContainer'
          value: '${storage.properties.primaryEndpoints.blob}${packages.name}'
          authentication: { type: 'SystemAssignedIdentity' }
        }
      }
      scaleAndConcurrency: { maximumInstanceCount: 40, instanceMemoryMB: 2048 }
      runtime: { name: 'python', version: '3.12' }
    }
  }
}

// ---------- Role assignments ----------

resource userOnAccount 'Microsoft.Authorization/roleAssignments@2022-04-01' = [for id in [role.foundryUser, role.openAiUser]: {
  name: guid(account.id, principalId, id)
  scope: account
  properties: { roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', id), principalId: principalId, principalType: 'User' }
}]

resource userOnSearch 'Microsoft.Authorization/roleAssignments@2022-04-01' = [for id in [role.searchIndexDataContributor, role.searchServiceContributor]: {
  name: guid(search.id, principalId, id)
  scope: search
  properties: { roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', id), principalId: principalId, principalType: 'User' }
}]

resource searchOnAccount 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(account.id, search.id, role.openAiUser)
  scope: account
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', role.openAiUser)
    principalId: search.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

resource functionOnStorage 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(storage.id, functionApp.id, role.storageBlobDataOwner)
  scope: storage
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', role.storageBlobDataOwner)
    principalId: functionApp.identity.principalId
    principalType: 'ServicePrincipal'
  }
}

output accountName string = account.name
output openAiEndpoint string = 'https://${account.name}.cognitiveservices.azure.com/'
output projectEndpoint string = 'https://${account.name}.services.ai.azure.com/api/projects/${project.name}'
output searchEndpoint string = 'https://${search.name}.search.windows.net'
output functionAppName string = functionApp.name
output functionBaseUrl string = 'https://${functionApp.properties.defaultHostName}/api'
output insightsName string = insights.name
