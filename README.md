# SharePoint RAG & Agent Platform

A system that indexes PDF files from Azure Blob Storage into Azure AI Search,
and (planned) lets users manage those files through a conversational agent.

**Status**

| Area | State |
|---|---|
| Part 1 - indexing pipeline | Implemented and deployed to Azure (Container Apps) |
| Managed Identity (Blob, Search, OpenAI) | Done. `AzureWebJobsStorage` still uses a connection string |
| Automated image build | Done (GitHub Actions -> GitHub Container Registry) |
| Automated deploy of a new revision | Not done (new revision is created manually in the portal) |
| Infrastructure as code (Bicep) | Not started (resources were created in the portal) |
| Part 2 - agent application | Not started |

## What the system does

- **Part 1 - Indexing:** every PDF that is created, updated or deleted in
  Blob Storage is automatically reflected in the search index.
- **Part 2 - Agent (planned):** a chat interface that lets users add, replace
  and delete files in natural language, executed as background jobs.

## How Part 1 works

    Blob Storage (documents) --BlobCreated/BlobDeleted--> Event Grid
        --> Storage Queue (blob-event-netanel) --> Azure Function (container)
        --> extract text -> chunk -> embed -> Azure AI Search

- **Trigger:** an Event Grid system topic on the storage account, filtered to
  the `documents` container, delivers events to a Storage Queue.
- **Worker:** a queue-triggered Azure Function runs in a container on Azure
  Container Apps. The image is built by GitHub Actions and published to GitHub
  Container Registry.
- **Retries:** a message is retried up to 5 times, then moved to the
  `blob-event-netanel-poison` queue, so a failure never disappears silently.
- **Stale events:** handlers check the blob's current state instead of
  trusting the event, so an old or out-of-order event cannot resurrect a
  deleted file or delete a live one.
- **Backfill / reconciliation:** `python indexer/index_document.py` indexes
  every PDF in the container, skips unchanged ones, and removes index entries
  whose blob no longer exists. It prints a run summary
  (indexed / skipped / failed / deleted).

## Identity and secrets

- The code builds its Azure clients in `indexer/clients.py`. If a key is set in
  the environment it is used (local development); if not, the client uses
  `DefaultAzureCredential` (Managed Identity in Azure).
- In Azure, the container app has a system-assigned managed identity with these
  roles: Storage Blob Data Contributor (Storage account), Search Index Data
  Contributor (Search service), Cognitive Services OpenAI User (Azure OpenAI).
  The Search service accepts both API keys and role-based access.
- The Storage account name is passed as `STORAGE_ACCOUNT_NAME`. The Search and
  OpenAI endpoints are configuration, not secrets.
- The only remaining secret in the deployed container is the
  `AzureWebJobsStorage` connection string used by the Functions host for the
  queue trigger and its internal state.
- Local development reads secrets from a git-ignored `.env` file and
  `indexer/local.settings.json`. Nothing sensitive is committed.

## Assumptions

- The file source is Azure Blob Storage.
- Azure AI Search runs on the Free tier (50 MB, 3 indexes, no SLA).
- Embeddings use Azure OpenAI `text-embedding-3-small` (1536 dimensions).