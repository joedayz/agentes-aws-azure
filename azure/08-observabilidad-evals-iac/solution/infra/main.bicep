// Foundry resource, project, model deployment, observability and data roles for the agents course.
// Deploy:  az deployment group create -g <rg> -f main.bicep -p principalId=<your object id>

@description('Region for every resource.')
param location string = resourceGroup().location

@description('Object id of the user (or group) that runs the agents.')
param principalId string

@description('Principal type of principalId.')
@allowed(['User', 'Group', 'ServicePrincipal'])
param principalType string = 'User'

@description('Foundry account name. It is also the public DNS name, so it must be unique.')
param accountName string = 'aic${uniqueString(resourceGroup().id)}'

param projectName string = 'support-agents'
param modelName string = 'gpt-5-mini'
param modelVersion string = '2025-08-07'

@description('Thousands of tokens per minute.')
@minValue(1)
param modelCapacity int = 50

var tags = { project: 'agents-course', managedBy: 'bicep' }
var roles = {
  foundryUser: '53ca6127-db72-4b80-b1b0-d745d6d5456d'
  openAiUser: '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd'
}

// ---------- Observability ----------

resource logs 'Microsoft.OperationalInsights/workspaces@2023-09-01' = {
  name: '${accountName}-logs'
  location: location
  tags: tags
  properties: {
    sku: { name: 'PerGB2018' }
    retentionInDays: 30
  }
}

resource insights 'Microsoft.Insights/components@2020-02-02' = {
  name: '${accountName}-insights'
  location: location
  tags: tags
  kind: 'web'
  properties: {
    Application_Type: 'web'
    WorkspaceResourceId: logs.id
  }
}

// ---------- Foundry ----------

resource account 'Microsoft.CognitiveServices/accounts@2026-11-01' = {
  name: accountName
  location: location
  tags: tags
  kind: 'AIServices'
  sku: { name: 'S0' }
  identity: { type: 'SystemAssigned' }
  properties: {
    customSubDomainName: accountName
    allowProjectManagement: true
    disableLocalAuth: true // Entra ID only: API keys are turned off
    publicNetworkAccess: 'Enabled'
  }
}

resource project 'Microsoft.CognitiveServices/accounts/projects@2026-11-01' = {
  parent: account
  name: projectName
  location: location
  tags: tags
  identity: { type: 'SystemAssigned' }
  properties: {
    description: 'Agents course project (Bicep)'
  }
}

resource model 'Microsoft.CognitiveServices/accounts/deployments@2026-11-01' = {
  parent: account
  name: modelName
  // The account accepts one write at a time. Without this, the project and the model are created in
  // parallel and the deployment fails with "RequestConflict: Another operation is in progress".
  dependsOn: [project]
  sku: {
    name: 'GlobalStandard'
    capacity: modelCapacity
  }
  properties: {
    model: {
      format: 'OpenAI'
      name: modelName
      version: modelVersion
    }
  }
}

// ---------- Data roles, scoped to the account only ----------

resource roleAssignments 'Microsoft.Authorization/roleAssignments@2022-04-01' = [for role in items(roles): {
  name: guid(account.id, principalId, role.value)
  scope: account
  properties: {
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', role.value)
    principalId: principalId
    principalType: principalType
  }
}]

output accountName string = account.name
output projectEndpoint string = 'https://${account.name}.services.ai.azure.com/api/projects/${project.name}'
output insightsName string = insights.name
output modelDeployment string = model.name
