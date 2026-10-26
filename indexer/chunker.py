import io
import os

from azure.storage.blob import BlobServiceClient
from dotenv import load_dotenv
from pypdf import PdfReader

CHUNK_SIZE = 800
OVERLAP = 100


def split_text(text, size=CHUNK_SIZE, overlap=OVERLAP):
    """Split text into chunks, preferring paragraph/sentence boundaries."""
    chunks = []
    start = 0
    while start < len(text):
        end = min(start + size, len(text))
        if end < len(text):
            window = text[start:end]
            cut = max(window.rfind("\n\n"), window.rfind(". "), window.rfind("\n"))
            if cut > size // 2:
                end = start + cut + 1
        piece = text[start:end].strip()
        if piece:
            chunks.append(piece)
        if end >= len(text):
            break
        start = max(end - overlap, start + 1)
    return chunks


def chunk_pdf(blob_name, data):
    reader = PdfReader(io.BytesIO(data))
    result = []
    for page_number, page in enumerate(reader.pages, start=1):
        text = page.extract_text() or ""
        for piece in split_text(text):
            result.append(
                {
                    "id": f"{blob_name}__{len(result):05d}",
                    "source": blob_name,
                    "page": page_number,
                    "chunk_index": len(result),
                    "text": piece,
                }
            )
    return result


if __name__ == "__main__":
    load_dotenv()
    service = BlobServiceClient.from_connection_string(
        os.environ["AZURE_STORAGE_CONNECTION_STRING"]
    )
    container = service.get_container_client(os.environ["BLOB_CONTAINER"])

    lines = []
    for blob in container.list_blobs():
        data = container.download_blob(blob.name).readall()
        chunks = chunk_pdf(blob.name, data)
        lines.append(f"{blob.name}: {len(chunks)} chunks")
        for c in chunks:
            lines.append(
                f"\n[{c['id']}] page={c['page']} len={len(c['text'])}\n{c['text']}"
            )

    with open("indexer/out_chunks.txt", "w", encoding="utf-8") as f:
        f.write("\n".join(lines))
    print("written to indexer/out_chunks.txt")