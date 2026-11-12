#!/usr/bin/env bash
# Run from Azure Cloud Shell (Bash) at the repo root.
set -euo pipefail

RG="${RG:-rg-rag-iac}"
LOCATION="${LOCATION:-swedencentral}"

az group create -n "$RG" -l "$LOCATION" >/dev/null
az bicep build --file infra/main.bicep --stdout >/dev/null
az deployment group what-if -g "$RG" --parameters infra/main.bicepparam
az deployment group create -g "$RG" --parameters infra/main.bicepparam \
  --query properties.outputs -o json