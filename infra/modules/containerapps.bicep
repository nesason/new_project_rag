// Three Container Apps: indexer (Part 1), API and worker (Part 2).
// API and worker share one image and differ by command.
param location string
param environmentId string
param apiAppName string
param workerAppName string
param indexerAppName string
param agentImage string
param indexerImage string
param storageAccountName string
param documentsContainer string = 'documents'
param agentJobsQueueName string = 'agent-jobs'
param openAiEndpoint string
param chatDeployment string
param embeddingDeployment string
param embeddingDimensions string = ''
param searchEndpoint string
param searchIndexName string
param appInsightsConnectionString string
param adminUserIds string = ''
param apiMinReplicas int = 1

// Easy Auth is enabled only when both values are supplied (second deployment).
param authClientId string = ''
@secure()
param authClientSecret string = ''

var enableAuth = !empty(authClientId) && !empty(authClientSecret)

resource storage 'Microsoft.Storage/storageAccounts@2023-05-01' existing = {
  name: storageAccountName
}

// Only AzureWebJobsStorage (Functions host) needs a key. Built at deploy time,
// stored as a Container App secret, never in source control.
var webJobsConnection = 'DefaultEndpointsProtocol=https;AccountName=${storageAccountName};AccountKey=${storage.listKeys().keys[0].value};EndpointSuffix=${environment().suffixes.storage}'

var sharedEnv = concat([
  { name: 'STORAGE_ACCOUNT_NAME', value: storageAccountName }
  { name: 'BLOB_CONTAINER', value: documentsContainer }
  { name: 'AZURE_OPENAI_ENDPOINT', value: openAiEndpoint }
  { name: 'AZURE_OPENAI_EMBEDDING_DEPLOYMENT', value: embeddingDeployment }
  { name: 'AZURE_SEARCH_ENDPOINT', value: searchEndpoint }
  { name: 'AZURE_SEARCH_INDEX', value: searchIndexName }
  { name: 'APPLICATIONINSIGHTS_CONNECTION_STRING', value: appInsightsConnectionString }
], empty(embeddingDimensions) ? [] : [
  { name: 'EMBEDDING_DIMENSIONS', value: embeddingDimensions }
])

// ALLOW_ANONYMOUS is deliberately never set in the cloud.
var agentEnv = concat(sharedEnv, [
  { name: 'AZURE_OPENAI_CHAT_DEPLOYMENT', value: chatDeployment }
  { name: 'ADMIN_USER_IDS', value: adminUserIds }
])

// ---------- API (FastAPI + static web, SSE) ----------
resource api 'Microsoft.App/containerApps@2024-03-01' = {
  name: apiAppName
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    managedEnvironmentId: environmentId
    configuration: {
      activeRevisionsMode: 'Single'
      ingress: {
        external: true
        targetPort: 8000
        transport: 'auto'
        allowInsecure: false
      }
      secrets: enableAuth ? [
        {
          name: 'auth-client-secret'
          value: authClientSecret
        }
      ] : []
    }
    template: {
      containers: [
        {
          name: 'api'
          image: agentImage
          resources: {
            cpu: json('0.5')
            memory: '1Gi'
          }
          env: agentEnv
        }
      ]
      scale: {
        minReplicas: apiMinReplicas
        maxReplicas: 3
        rules: [
          {
            name: 'http'
            http: {
              metadata: {
                concurrentRequests: '30'
              }
            }
          }
        ]
      }
    }
  }
}

// Easy Auth: unauthenticated requests are redirected to Entra sign-in.
resource auth 'Microsoft.App/containerApps/authConfigs@2024-03-01' = if (enableAuth) {
  parent: api
  name: 'current'
  properties: {
    platform: {
      enabled: true
    }
    globalValidation: {
      unauthenticatedClientAction: 'RedirectToLoginPage'
      redirectToProvider: 'azureactivedirectory'
    }
    identityProviders: {
      azureActiveDirectory: {
        enabled: true
        registration: {
          openIdIssuer: '${environment().authentication.loginEndpoint}${tenant().tenantId}/v2.0'
          clientId: authClientId
          clientSecretSettingName: 'auth-client-secret'
        }
      }
    }
  }
}

// ---------- Worker (queue consumer, scales to zero on queue length) ----------
// ---------- Worker (queue consumer, scales to zero on queue length) ----------
// The KEDA scale rule authenticates with a connection-string secret, because the
// CustomScaleRule schema has no managed-identity option (only `auth`). The worker
// code itself still uses its managed identity. Documented in LIMITATIONS.md.
resource worker 'Microsoft.App/containerApps@2024-03-01' = {
  name: workerAppName
  location: location
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    managedEnvironmentId: environmentId
    configuration: {
      activeRevisionsMode: 'Single'
      secrets: [
        {
          name: 'queue-scale-connection'
          value: webJobsConnection
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'worker'
          image: agentImage
          command: [
            'python'
            '-m'
            'agent.worker.worker'
          ]
          resources: {
            cpu: json('0.5')
            memory: '1Gi' // the worker loads up to 100 MB of PDF into memory
          }
          env: agentEnv
        }
      ]
      scale: {
        minReplicas: 0
        maxReplicas: 3
        rules: [
          {
            name: 'agent-jobs-queue'
            custom: {
              type: 'azure-queue'
              metadata: {
                queueName: agentJobsQueueName
                queueLength: '1'
              }
              auth: [
                {
                  secretRef: 'queue-scale-connection'
                  triggerParameter: 'connection'
                }
              ]
            }
          }
        ]
      }
    }
  }
}

// ---------- Indexer (Azure Function in a container, Part 1) ----------
// TODO verify kind/ingress against `az containerapp show` of the existing app.
// ---------- Indexer (Azure Function in a container, Part 1) ----------
// Matches the live app: kind functionapp, no ingress (it only consumes the queue),
// min 1 replica because scale-to-zero did not wake the Functions host.
resource indexer 'Microsoft.App/containerApps@2024-03-01' = {
  name: indexerAppName
  location: location
  #disable-next-line BCP187
  kind: 'functionapp'
  identity: {
    type: 'SystemAssigned'
  }
  properties: {
    managedEnvironmentId: environmentId
    configuration: {
      activeRevisionsMode: 'Single'
      secrets: [
        {
          name: 'webjobs-storage'
          value: webJobsConnection
        }
      ]
    }
    template: {
      containers: [
        {
          name: 'indexer'
          image: indexerImage
          resources: {
            cpu: json('1')
            memory: '2Gi'
          }
          env: concat(sharedEnv, [
            { name: 'AzureWebJobsStorage', secretRef: 'webjobs-storage' }
            { name: 'APPLICATIONINSIGHTS_AUTHENTICATION_STRING', value: 'Authorization=AAD' }
          ])
        }
      ]
      scale: {
        minReplicas: 1
        maxReplicas: 3
      }
    }
  }
}

output apiFqdn string = api.properties.configuration.ingress.fqdn
output apiPrincipalId string = api.identity.principalId
output workerPrincipalId string = worker.identity.principalId
output indexerPrincipalId string = indexer.identity.principalId
