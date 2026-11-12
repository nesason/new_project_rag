using 'main.bicep'

param namePrefix = 'ragiac'
param searchSku = 'basic'

// Free-trial limits: one Container Apps environment and (in practice) one OpenAI
// account per subscription. For an empty subscription, delete these four lines.
param existingEnvironmentName = 'managedEnvironment-rgragdemo-b408'
param existingEnvironmentResourceGroup = 'rg-rag-demo'
param existingOpenAiName = 'oai-rag-demo-netanel'
param existingOpenAiResourceGroup = 'rg-rag-demo'
