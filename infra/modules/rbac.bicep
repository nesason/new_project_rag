// Role assignments for the three managed identities. Role IDs are Azure built-ins.
param storageAccountName string
param searchServiceName string
param openAiAccountName string
param appInsightsName string
param apiPrincipalId string
param workerPrincipalId string
param indexerPrincipalId string

var blobContributor = 'ba92f5b4-2d11-453d-a403-e96b0029c9fe' // Storage Blob Data Contributor (includes user delegation key)
var queueContributor = '974c5e8b-45b9-4653-ba55-5f855dd0fb88' // Storage Queue Data Contributor
var tableContributor = '0a9a7e1f-b9d0-4cc4-a60d-0319b160aaa3' // Storage Table Data Contributor
var searchContributor = '8ebe5a00-799e-43f5-93ac-243d3dce84a7' // Search Index Data Contributor
var searchReader = '1407120a-92aa-4202-b7e9-c0e9a7bc8f08' // Search Index Data Reader
var openAiUser = '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd' // Cognitive Services OpenAI User
var metricsPublisher = '3913510d-42f4-4e42-8a64-420c390055eb' // Monitoring Metrics Publisher

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: storageAccountName
}
resource search 'Microsoft.Search/searchServices@2023-11-01' existing = {
  name: searchServiceName
}
resource openai 'Microsoft.CognitiveServices/accounts@2024-10-01' existing = {
  name: openAiAccountName
}
resource appInsights 'Microsoft.Insights/components@2020-02-02' existing = {
  name: appInsightsName
}

var storageAssignments = [
  { key: 'api-blob', principalId: apiPrincipalId, roleId: blobContributor }
  { key: 'api-queue', principalId: apiPrincipalId, roleId: queueContributor }
  { key: 'api-table', principalId: apiPrincipalId, roleId: tableContributor }
  { key: 'worker-blob', principalId: workerPrincipalId, roleId: blobContributor }
  { key: 'worker-queue', principalId: workerPrincipalId, roleId: queueContributor }
  { key: 'worker-table', principalId: workerPrincipalId, roleId: tableContributor }
  { key: 'indexer-blob', principalId: indexerPrincipalId, roleId: blobContributor }
]

var searchAssignments = [
  { key: 'api-search', principalId: apiPrincipalId, roleId: searchReader }
  { key: 'indexer-search', principalId: indexerPrincipalId, roleId: searchContributor }
]

var openAiAssignments = [
  { key: 'api-openai', principalId: apiPrincipalId, roleId: openAiUser }
  { key: 'indexer-openai', principalId: indexerPrincipalId, roleId: openAiUser }
]

resource storageRoles 'Microsoft.Authorization/roleAssignments@2022-04-01' = [for a in storageAssignments: {
  name: guid(storage.id, a.key, a.roleId)
  scope: storage
  properties: {
    principalId: a.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', a.roleId)
  }
}]

resource searchRoles 'Microsoft.Authorization/roleAssignments@2022-04-01' = [for a in searchAssignments: {
  name: guid(search.id, a.key, a.roleId)
  scope: search
  properties: {
    principalId: a.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', a.roleId)
  }
}]

resource openAiRoles 'Microsoft.Authorization/roleAssignments@2022-04-01' = [for a in openAiAssignments: {
  name: guid(openai.id, a.key, a.roleId)
  scope: openai
  properties: {
    principalId: a.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', a.roleId)
  }
}]

// The indexer sends telemetry with Entra auth (APPLICATIONINSIGHTS_AUTHENTICATION_STRING=Authorization=AAD).
resource telemetryRole 'Microsoft.Authorization/roleAssignments@2022-04-01' = {
  name: guid(appInsights.id, 'indexer-telemetry', metricsPublisher)
  scope: appInsights
  properties: {
    principalId: indexerPrincipalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', metricsPublisher)
  }
}
