// OpenAI role assignments. Separate module because the OpenAI account may live in
// another resource group (free-trial subscriptions cannot create a second account).
param openAiAccountName string
param apiPrincipalId string
param indexerPrincipalId string

var openAiUser = '5e0bd9bd-7b93-4f28-af87-19fc36ad61bd' // Cognitive Services OpenAI User

resource openai 'Microsoft.CognitiveServices/accounts@2024-10-01' existing = {
  name: openAiAccountName
}

var assignments = [
  { key: 'api-openai', principalId: apiPrincipalId }
  { key: 'indexer-openai', principalId: indexerPrincipalId }
]

resource roles 'Microsoft.Authorization/roleAssignments@2022-04-01' = [for a in assignments: {
  name: guid(openai.id, a.key, openAiUser)
  scope: openai
  properties: {
    principalId: a.principalId
    principalType: 'ServicePrincipal'
    roleDefinitionId: subscriptionResourceId('Microsoft.Authorization/roleDefinitions', openAiUser)
  }
}]
