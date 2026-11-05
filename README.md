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
## Embedding model migration

The vector field depends on the embedding model and its dimensions, so changing
either one needs a new index. The procedure that was built and exercised:

1. Create a second index next to the live one (`documents-index-v2`, 768
   dimensions) with `create_index.py`. The dimensions come from
   `EMBEDDING_DIMENSIONS`, and `embedder.py` passes the same value to the
   embedding call (`text-embedding-3` models accept a `dimensions` parameter).
2. Fill it with the backfill (`index_document.py`), pointed at the new index
   with environment variables in the terminal only. The live system is not
   touched.
3. Compare retrieval on both indexes (`compare_indexes.py` hybrid,
   `compare_vector.py` vector only) and calibrate a similarity threshold
   (`calibrate_threshold.py`).
4. Switch the container app by changing **both** `AZURE_SEARCH_INDEX` and
   `EMBEDDING_DIMENSIONS` in one revision. Changing only one of them makes
   writes fail on a vector-size mismatch. Run the backfill again right after the
   switch to catch files uploaded in between (it is idempotent).
5. Roll back by restoring both variables; the old index stays untouched until
   it is deleted.

What was tested: the container app was switched to the 768-dimension index, and
a file uploaded afterwards appeared in the new index and not in the old one.
It was then switched back, and a file uploaded afterwards appeared in the old
index. The new index was filled by the backfill before the switch.

**Decision: stay on the 1536-dimension index.** On 12 queries over a small
corpus (4 documents, mostly English technical terms plus one Hebrew letter),
the ranking was almost identical on both indexes, so no quality difference
could be measured. Shorter vectors would save about half of the vector storage,
but the index uses about 1 MB of the 50 MB Free tier, so the saving does not
matter at this size. `documents-index-v2` was left as a documented fallback and
is not kept in sync with new uploads.

Similarity thresholds depend on the model and the dimensions, so a model change
requires recalibrating them. A first calibration on vector-only search
separated queries that have an answer from unrelated ones (lowest relevant
score 0.649, highest unrelated 0.603, on the 1536-dimension index). It is
optimistic: several of the relevant queries were close paraphrases of the
document text, and it is not wired into any code yet.
## Assumptions

- The file source is Azure Blob Storage.
- Azure AI Search runs on the Free tier (50 MB, 3 indexes, no SLA).
- Embeddings use Azure OpenAI `text-embedding-3-small` (1536 dimensions).