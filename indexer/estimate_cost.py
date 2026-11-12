import io
import os

from dotenv import load_dotenv

load_dotenv()

from pypdf import PdfReader

from chunker import chunk_pdf
from clients import get_blob_service
from embedder import DEPLOYMENT, DIMENSIONS, client

# Edit after checking the official Azure pricing page for your region.
PRICE_PER_MILLION_TOKENS = 0.02
# Pages in the "average PDF" scenarios to print.
SCENARIO_PAGES = [10, 30, 100]

container = get_blob_service().get_container_client(os.environ["BLOB_CONTAINER"])
extra = {"dimensions": DIMENSIONS} if DIMENSIONS else {}

rows = []
for blob in container.list_blobs():
    data = container.download_blob(blob.name).readall()
    pages = len(PdfReader(io.BytesIO(data)).pages)
    chunks = chunk_pdf(blob.name, data)
    texts = [c["text"] for c in chunks]
    tokens = 0
    for i in range(0, len(texts), 16):
        r = client.embeddings.create(model=DEPLOYMENT, input=texts[i : i + 16], **extra)
        tokens += r.usage.total_tokens
    rows.append(
        {
            "mb": len(data) / 1e6,
            "pages": pages,
            "chunks": len(chunks),
            "chars": sum(len(t) for t in texts),
            "tokens": tokens,
        }
    )
    print(
        f"doc {len(rows)}: {rows[-1]['mb']:.2f} MB, {pages} pages, "
        f"{len(chunks)} chunks, {rows[-1]['chars']} chars, {tokens} tokens"
    )

n = len(rows)
tot_pages = sum(r["pages"] for r in rows)
tot_chunks = sum(r["chunks"] for r in rows)
tot_chars = sum(r["chars"] for r in rows)
tot_tokens = sum(r["tokens"] for r in rows)

print()
print(f"documents: {n}, pages: {tot_pages}, chunks: {tot_chunks}, tokens: {tot_tokens}")
print(f"chars per token: {tot_chars / tot_tokens:.2f}")
print(f"tokens per page: {tot_tokens / tot_pages:.0f}")
print(f"chunks per page: {tot_chunks / tot_pages:.2f}")
print(f"tokens per chunk: {tot_tokens / tot_chunks:.0f}")
print(f"cost of this run: ${tot_tokens * PRICE_PER_MILLION_TOKENS / 1e6:.5f}")

print()
print(f"scenario: 1,000 PDFs at price ${PRICE_PER_MILLION_TOKENS}/1M tokens")
for p in SCENARIO_PAGES:
    tokens = tot_tokens / tot_pages * p * 1000
    chunks = tot_chunks / tot_pages * p * 1000
    cost = tokens * PRICE_PER_MILLION_TOKENS / 1e6
    print(f"  {p} pages/PDF: {tokens / 1e6:.1f}M tokens, {chunks:,.0f} chunks, ${cost:.2f}")