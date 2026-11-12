using 'main.bicep'

param namePrefix = 'ragiac'
param searchSku = 'basic'

// Free-trial limit: one Container Apps environment per subscription.
param existingEnvironmentName = 'managedEnvironment-rgragdemo-b408'
param existingEnvironmentResourceGroup = 'rg-rag-demo'
