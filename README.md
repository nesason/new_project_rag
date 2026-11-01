# SharePoint RAG & Agent Platform

A system that indexes PDF files from Azure Blob Storage into Azure AI Search,
and (planned) lets users manage those files through a conversational agent.

**Status**

| Area | State |
|---|---|
| Part 1 - indexing pipeline | Implemented and deployed to Azure (Container Apps) |
| Part 2 - agent application | Not started |
| Infrastructure as code (Bicep) | Not started (resources were created in the portal) |
| Managed Identity / no secrets in app settings | Not started |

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
  whose blob no longer exists. It also prints a run summary
  (indexed / skipped / failed / deleted).

## Assumptions

- The file source is Azure Blob Storage.
- Azure AI Search runs on the Free tier (50 MB, 3 indexes, no SLA).
- Embeddings use Azure OpenAI `text-embedding-3-small` (1536 dimensions). The
  deployment name is configured through `AZURE_OPENAI_EMBEDDING_DEPLOYMENT`.
- PDF text extraction uses `pypdf`. It was evaluated against `pdfplumber` and
  `PyMuPDF` on a real Hebrew PDF: `pypdf` returned the cleanest logical text,
  `pdfplumber` returned reversed Hebrew, and `PyMuPDF` fragmented lines (its
  2.0 release also crashed under Python 3.14 and it is AGPL-licensed).
- Scanned PDFs (OCR) are out of scope. They are reported as
  `failed: no text extracted`. Azure Document Intelligence is the planned
  upgrade path.
- Chunking: ~800 characters with 100 characters overlap, split preferably at
  paragraph or sentence boundaries. Each chunk keeps source file, page number
  and chunk index so answers can cite the exact file and page.
- Index writes are idempotent. The document ID is a hash of the file name
  (so Hebrew file names are safe as index keys), and each chunk ID is
  `<doc_id>__<chunk_index>`. A content hash of the file makes re-processing
  unchanged content a no-op; when content changes, all old chunks of that
  document are deleted before the new ones are written, so only one version
  ever exists in the index.
- The index schema stores, per chunk: the original file name, page number,
  chunk index, content hash, text (keyword search) and a 1536-dimension
  embedding (vector search), which supports hybrid retrieval, filtering by
  source, and exact citations.
- Hosting: Flex Consumption and App Service are blocked on a Free trial
  subscription, and Consumption (Windows) does not support Python, so the
  function runs as a container on Azure Container Apps (Python 3.12 image).
  Local development used Python 3.14.
- The container runs with a minimum of 1 replica: scale-to-zero did not wake
  the app on queue messages in this setup (the trigger sync failed), so a
  always-on replica polls the queue. A KEDA queue scale rule would be the
  production fix.
- Freshness: measured at roughly 30 seconds for a ~3 MB, 26-chunk PDF locally
  (single measurement). Expect it to grow with document size and the queue
  polling interval, which is up to one minute when the queue is idle.
- Local development reads secrets from a git-ignored `.env` file and
  `local.settings.json`. In the deployed container the keys are currently
  plain environment variables (see Limitations).

## Getting Started

### Prerequisites

- Python 3.12 or newer
- Azure Functions Core Tools (for running the function locally)
- An Azure subscription with a Storage Account (container `documents`),
  an Azure AI Search service and an Azure OpenAI resource with a
  `text-embedding-3-small` deployment

### Setup

    python -m venv .venv
    .venv\Scripts\activate
    pip install -r requirements.txt

### Configuration

Create a `.env` file in the repository root (it is git-ignored):

    AZURE_STORAGE_CONNECTION_STRING=<your storage connection string>
    BLOB_CONTAINER=documents
    AZURE_OPENAI_ENDPOINT=<your Azure OpenAI endpoint>
    AZURE_OPENAI_KEY=<your Azure OpenAI key>
    AZURE_OPENAI_EMBEDDING_DEPLOYMENT=text-embedding-3-small
    AZURE_SEARCH_ENDPOINT=<your Azure AI Search endpoint>
    AZURE_SEARCH_KEY=<your Azure AI Search admin key>
    AZURE_SEARCH_INDEX=documents-index

To run the function locally, also create `indexer/local.settings.json`
(git-ignored) with `AzureWebJobsStorage` set to the storage connection string
and `FUNCTIONS_WORKER_RUNTIME` set to `python`.

### Run

    python indexer\create_index.py     # once: creates the search index
    python indexer\index_document.py   # backfill: indexes every PDF, removes orphans
    python indexer\check_index.py      # prints chunk counts per document

    cd indexer
    func start                         # run the queue-triggered function locally

## Deployment (current state)

1. GitHub Actions (`.github/workflows/build-indexer.yml`) builds
   `indexer/Dockerfile` and pushes `ghcr.io/<owner>/rag-indexer:latest` on
   every change under `indexer/`. The package is public and contains no
   secrets (`.dockerignore` excludes `.env` and `local.settings.json`).
2. An Azure Container App (Container Apps environment, Application Insights,
   Log Analytics) runs that image with the environment variables listed above.
3. These Azure resources were created in the portal. Bicep is not written yet.

## Verified behaviour

| Scenario | Result |
|---|---|
| Upload new PDF | Indexed automatically in the cloud (31 chunks for the test file) |
| Re-upload identical file | `skipped`, no embedding calls |
| Replace file with different content | Old chunks deleted, new chunks written (`replaced N`) |
| Delete file | All of its chunks removed from the index |
| Scanned / unreadable PDF | Reported as `failed`, run continues |
| Trigger failure | Message retried 5 times, then lands in the poison queue |
| Backfill after missed events | `index_document.py` indexes what the trigger missed and removes orphans |

An incident worth noting: two uploads ended up in the poison queue because the
`AZURE_SEARCH_KEY` set in the container did not match the real key. The poison
queue made the failure visible, and the backfill script indexed the two
documents afterwards.

## Limitations (summary)

- Part 2 (agent, background jobs, authentication, permissions) is not built.
- No infrastructure as code yet; resources were created manually.
- Secrets are plain environment variables in the container app. Planned:
  Managed Identity for Storage, Search and OpenAI, Key Vault for the rest.
- Orphan detection reads at most 1000 index entries per query and needs
  paging for larger indexes.
- Chunking is character-based and not aware of document structure.
- Hebrew extraction was validated on a single document.
- Costs are not yet modelled; see `docs/ARCHITECTURE.md` (to be written).

## Architecture

(To be completed. See docs/ARCHITECTURE.md.)