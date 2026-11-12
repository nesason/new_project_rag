// Azure AI Search. SKU is a parameter: 'free' for the demo (one per subscription,
// 50 MB, no SLA), 'basic' from ~1,000 files. The index itself is created by a
// data-plane script (indexer/create_index.py), not by Bicep.
param location string
param serviceName string

@allowed([
  'free'
  'basic'
  'standard'
])
param sku string = 'free'

resource search 'Microsoft.Search/searchServices@2023-11-01' = {
  name: serviceName
  location: location
  sku: {
    name: sku
  }
  properties: {
    replicaCount: 1
    partitionCount: 1
    hostingMode: 'default'
    publicNetworkAccess: 'enabled'
    disableLocalAuth: false
    // "Both": managed identity (RBAC) and API keys. Code uses RBAC in the cloud.
    authOptions: {
      aadOrApiKey: {
        aadAuthFailureMode: 'http401WithBearerChallenge'
      }
    }
  }
}

output serviceName string = search.name
output serviceId string = search.id
output endpoint string = 'https://${search.name}.search.windows.net'
