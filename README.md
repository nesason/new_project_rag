# SharePoint RAG & Agent Platform

A system that indexes PDF files from Azure Blob Storage into Azure AI Search,
and lets users manage those files through a conversational agent.

## What the system does

- **Part 1 - Indexing:** every PDF that is created, updated or deleted in
  Blob Storage is automatically reflected in the search index.
- **Part 2 - Agent:** a chat interface that lets users add, replace and
  delete files in natural language, executed as background jobs.

## Assumptions

- The file source is Azure Blob Storage.
- Azure AI Search runs on the Free tier (50 MB, 3 indexes, no SLA).
- PDF text extraction uses `pypdf`. It was evaluated against `pdfplumber` and
  `PyMuPDF` on a real Hebrew PDF: `pypdf` returned the cleanest logical text,
  `pdfplumber` returned reversed Hebrew, and `PyMuPDF` fragmented lines.
- Scanned PDFs (OCR) are out of scope. Azure Document Intelligence is the
  planned upgrade path.
- Local development reads secrets from a git-ignored `.env` file. In Azure,
  services will authenticate with Managed Identity, so no secrets are stored
  in source control.
- Chunking: ~800 characters with 100 characters overlap, split preferably at
  paragraph or sentence boundaries. Each chunk keeps source file, page number
  and chunk index so answers can cite the exact file and page.
- Embeddings use Azure OpenAI `text-embedding-3-small` (1536 dimensions). The
  deployment name is configured through the
  `AZURE_OPENAI_EMBEDDING_DEPLOYMENT` environment variable.
- Index writes are idempotent. The document ID is a hash of the file name
  (so Hebrew file names are safe as index keys), and each chunk ID is
  `<doc_id>__<chunk_index>`. A content hash of the file makes re-processing
  unchanged content a no-op; when content changes, all old chunks of that
  document are deleted before the new ones are written, so only one version
  ever exists in the index.
- The index schema stores, per chunk: the original file name, page number,
  chunk index, text (keyword search) and a 1536-dimension embedding (vector
  search), which supports hybrid retrieval, filtering by source, and exact
  citations.
  - Indexing is event-driven: Blob Storage emits BlobCreated/BlobDeleted events
  through Event Grid into a Storage Queue, and a queue-triggered Azure
  Function applies them to the index. Observed freshness: roughly 30 seconds
  for a ~3 MB, 26-chunk PDF (single measurement; scales with document size).
- Handlers check the blob's current state rather than trusting the event, so
  stale or out-of-order events cannot resurrect a deleted file or delete a
  live one. Failures are retried up to 5 times, then moved to the poison queue.
- `python indexer\index_document.py` doubles as the on-demand backfill and as
  the reconciliation pass that removes index entries whose blob is gone.

## Getting Started

### Prerequisites

- Python 3.12 or newer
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

### Run

    python indexer\create_index.py     # once: creates the search index
    python indexer\index_document.py   # indexes every PDF in the container

## Architecture

(To be completed. See docs/ARCHITECTURE.md.)