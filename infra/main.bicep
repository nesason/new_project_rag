targetScope = 'resourceGroup'

param location string = resourceGroup().location

@minLength(3)
@maxLength(8)
param namePrefix string = 'ragiac'

@allowed([
  'free'
  'basic'
  'standard'
])
param searchSku string = 'free'

// Must match what the indexer image supports; the index is created by
// indexer/create_index.py with the same two values.
param searchIndexName string = 'documents-index-v2'
param embeddingDimensions string = '768'

param agentImageRepo string = 'ghcr.io/nesason/rag-agent'
param agentImageTag string = 'latest'
param indexerImage string = 'ghcr.io/nesason/rag-indexer:latest'

// Entra object IDs of admins (comma separated). Known only after first sign-in.
param adminUserIds string = ''

// Easy Auth: leave empty on the first deployment, fill after creating the app registration.
param authClientId string = ''
@secure()
param authClientSecret string = ''

// Free-trial subscriptions allow ONE Container Apps environment in total.
// Leave empty to create a new environment (normal case, empty subscription);
// set to reuse an existing one (it must be in the same region as `location`).
param existingEnvironmentName string = ''
param existingEnvironmentResourceGroup string = resourceGroup().name

// Same idea for Azure OpenAI: a free-trial subscription could not create a second
// account (InsufficientQuota). Empty = create a new account with both deployments;
// set = reuse an existing account and its deployments.
param existingOpenAiName string = ''
param existingOpenAiResourceGroup string = resourceGroup().name
param existingChatDeployment string = 'chat'
param existingEmbeddingDeployment string = 'text-embedding-3-small'

var useExistingEnvironment = !empty(existingEnvironmentName)
var useExistingOpenAi = !empty(existingOpenAiName)
var suffix = uniqueString(resourceGroup().id)
var storageName = take(toLower('st${namePrefix}${suffix}'), 24)
var searchName = toLower('srch-${namePrefix}-${take(suffix, 6)}')
var openAiName = toLower('oai-${namePrefix}-${take(suffix, 6)}')
var apiAppName = 'ca-${namePrefix}-api'
var workerAppName = 'ca-${namePrefix}-worker'
var indexerAppName = 'ca-${namePrefix}-indexer'

// Hardcoded in indexer/function_app.py (queue_name="blob-event-netanel"). Do not change.
var eventQueueName = 'blob-event-netanel'

module monitoring 'modules/monitoring.bicep' = {
  name: 'monitoring'
  params: {
    location: location
    namePrefix: namePrefix
  }
}

module environment 'modules/environment.bicep' = if (!useExistingEnvironment) {
  name: 'environment'
  params: {
    location: location
    environmentName: 'cae-${namePrefix}'
    workspaceName: monitoring.outputs.workspaceName
  }
}

resource existingEnvironment 'Microsoft.App/managedEnvironments@2024-03-01' existing = if (useExistingEnvironment) {
  name: existingEnvironmentName
  scope: resourceGroup(existingEnvironmentResourceGroup)
}

var environmentId = useExistingEnvironment ? existingEnvironment!.id : environment!.outputs.environmentId
var environmentDomain = useExistingEnvironment ? existingEnvironment!.properties.defaultDomain : environment!.outputs.defaultDomain

module storage 'modules/storage.bicep' = {
  name: 'storage'
  params: {
    location: location
    accountName: storageName
    eventQueueName: eventQueueName
    // The API FQDN is <app>.<environment default domain>, known before the app exists.
    corsOrigins: [
      'https://${apiAppName}.${environmentDomain}'
    ]
  }
}

module eventgrid 'modules/eventgrid.bicep' = {
  name: 'eventgrid'
  params: {
    location: location
    storageAccountId: storage.outputs.accountId
    storageAccountName: storage.outputs.accountName
    eventQueueName: eventQueueName
  }
}

module search 'modules/search.bicep' = {
  name: 'search'
  params: {
    location: location
    serviceName: searchName
    sku: searchSku
  }
}

module openai 'modules/openai.bicep' = if (!useExistingOpenAi) {
  name: 'openai'
  params: {
    location: location
    accountName: openAiName
  }
}

resource existingOpenAi 'Microsoft.CognitiveServices/accounts@2024-10-01' existing = if (useExistingOpenAi) {
  name: existingOpenAiName
  scope: resourceGroup(existingOpenAiResourceGroup)
}

var openAiAccountName = useExistingOpenAi ? existingOpenAiName : openAiName
var openAiResourceGroupName = useExistingOpenAi ? existingOpenAiResourceGroup : resourceGroup().name
var openAiEndpoint = useExistingOpenAi ? existingOpenAi!.properties.endpoint : openai!.outputs.endpoint
var chatDeployment = useExistingOpenAi ? existingChatDeployment : openai!.outputs.chatDeploymentName
var embeddingDeployment = useExistingOpenAi ? existingEmbeddingDeployment : openai!.outputs.embeddingDeploymentName

module apps 'modules/containerapps.bicep' = {
  name: 'apps'
  params: {
    location: location
    environmentId: environmentId
    apiAppName: apiAppName
    workerAppName: workerAppName
    indexerAppName: indexerAppName
    agentImage: '${agentImageRepo}:${agentImageTag}'
    indexerImage: indexerImage
    storageAccountName: storage.outputs.accountName
    openAiEndpoint: openAiEndpoint
    chatDeployment: chatDeployment
    embeddingDeployment: embeddingDeployment
    embeddingDimensions: embeddingDimensions
    searchEndpoint: search.outputs.endpoint
    searchIndexName: searchIndexName
    appInsightsConnectionString: monitoring.outputs.appInsightsConnectionString
    adminUserIds: adminUserIds
    authClientId: authClientId
    authClientSecret: authClientSecret
  }
}

module rbac 'modules/rbac.bicep' = {
  name: 'rbac'
  params: {
    storageAccountName: storage.outputs.accountName
    searchServiceName: search.outputs.serviceName
    appInsightsName: monitoring.outputs.appInsightsName
    apiPrincipalId: apps.outputs.apiPrincipalId
    workerPrincipalId: apps.outputs.workerPrincipalId
    indexerPrincipalId: apps.outputs.indexerPrincipalId
  }
}

// Deployed into the OpenAI account's resource group (may differ from this one).
module rbacOpenAi 'modules/rbac-openai.bicep' = {
  name: 'rbac-openai'
  scope: resourceGroup(openAiResourceGroupName)
  params: {
    openAiAccountName: openAiAccountName
    apiPrincipalId: apps.outputs.apiPrincipalId
    indexerPrincipalId: apps.outputs.indexerPrincipalId
  }
}

output apiUrl string = 'https://${apps.outputs.apiFqdn}'
output searchEndpoint string = search.outputs.endpoint
output storageAccountName string = storage.outputs.accountName
output openAiEndpoint string = openAiEndpoint
