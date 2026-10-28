import hashlib
import os

from azure.core.credentials import AzureKeyCredential
from azure.search.documents import SearchClient
from azure.storage.blob import BlobServiceClient
from dotenv import load_dotenv

from chunker import chunk_pdf
from embedder import embed_texts

load_dotenv()

search = SearchClient(
    endpoint=os.environ["AZURE_SEARCH_ENDPOINT"],
    index_name=os.environ["AZURE_SEARCH_INDEX"],
    credential=AzureKeyCredential(os.environ["AZURE_SEARCH_KEY"]),
)


def sha(text_or_bytes):
    if isinstance(text_or_bytes, str):
        text_or_bytes = text_or_bytes.encode("utf-8")
    return hashlib.sha256(text_or_bytes).hexdigest()


def existing_ids(doc_id):
    results = search.search(
        search_text="*", filter=f"doc_id eq '{doc_id}'", select=["id", "content_hash"], top=1000
    )
    return [(r["id"], r["content_hash"]) for r in results]


def delete_document(doc_id):
    ids = [i for i, _ in existing_ids(doc_id)]
    if ids:
        search.delete_documents([{"id": i} for i in ids])
    return len(ids)


def index_blob(blob_name, data):
    doc_id = sha(blob_name)[:32]
    content_hash = sha(data)

    current = existing_ids(doc_id)
    if current and all(h == content_hash for _, h in current):
        return "skipped"

    deleted = delete_document(doc_id)

    chunks = chunk_pdf(blob_name, data)
    if not chunks:
        return "failed: no text extracted"
    vectors = embed_texts([c["text"] for c in chunks])

    docs = []
    for c, v in zip(chunks, vectors):
        docs.append(
            {
                "id": f"{doc_id}__{c['chunk_index']:05d}",
                "doc_id": doc_id,
                "source": blob_name,
                "page": c["page"],
                "chunk_index": c["chunk_index"],
                "content_hash": content_hash,
                "text": c["text"],
                "embedding": v,
            }
        )
    search.upload_documents(docs)
    return f"indexed {len(docs)} chunks (replaced {deleted})"


if __name__ == "__main__":
    service = BlobServiceClient.from_connection_string(
        os.environ["AZURE_STORAGE_CONNECTION_STRING"]
    )
    container = service.get_container_client(os.environ["BLOB_CONTAINER"])
    for blob in container.list_blobs():
        data = container.download_blob(blob.name).readall()
        try:
            status = index_blob(blob.name, data)
        except Exception as e:
            status = f"failed: {e}"
        print(f"{blob.name}: {status}")