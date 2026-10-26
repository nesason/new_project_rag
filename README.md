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
- Embeddings use Azure OpenAI `text-embedding-3-small`.
- PDF text extraction uses `pypdf`. It was evaluated against `pdfplumber` and
  `PyMuPDF` on a real Hebrew PDF: `pypdf` returned the cleanest logical text,
  `pdfplumber` returned reversed Hebrew, and `PyMuPDF` fragmented lines.
- Scanned PDFs (OCR) are out of scope. Azure Document Intelligence is the
  planned upgrade path.
- Local development reads the Blob Storage connection string from a
  git-ignored `.env` file. In Azure, services will authenticate with Managed
  Identity, so no secrets are stored in source control.
  - Chunking: ~800 characters with 100 characters overlap, split preferably at
  paragraph or sentence boundaries. Each chunk keeps source file, page number
  and chunk index so answers can cite the exact file and page.
  - Embeddings use Azure OpenAI `text-embedding-3-small` (1536 dimensions),
  deployed under the deployment name `text-embedding-3-small`. The
  deployment name is configured through the `AZURE_OPENAI_EMBEDDING_DEPLOYMENT`
  environment variable.

## Getting Started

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

### Run

    python indexer\embedder.py
## Architecture

(To be completed. See docs/ARCHITECTURE.md.)