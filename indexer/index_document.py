import hashlib
import os
import time

from dotenv import load_dotenv

load_dotenv()

from chunker import chunk_pdf
from clients import get_blob_service, get_search_client
from embedder import embed_texts

search = get_search_client()

BATCH = 500
PAGE = 1000
MAX_DELETE_ROUNDS = 50


def sha(text_or_bytes):
    if isinstance(text_or_bytes, str):
        text_or_bytes = text_or_bytes.encode("utf-8")
    return hashlib.sha256(text_or_bytes).hexdigest()


def _scan(select, flt=None):
    """Yield every matching row, one page of PAGE rows at a time."""
    skip = 0
    while True:
        page = list(
            search.search(
                search_text="*", filter=flt, select=select, top=PAGE, skip=skip
            )
        )
        yield from page
        if len(page) < PAGE:
            break
        skip += PAGE


def existing_ids(doc_id):
    rows = _scan(["id", "content_hash"], f"doc_id eq '{doc_id}'")
    return [(r["id"], r["content_hash"]) for r in rows]


def delete_ids(ids):
    for i in range(0, len(ids), BATCH):
        search.delete_documents([{"id": x} for x in ids[i : i + BATCH]])
    return len(ids)


def _delete_where(flt):
    """Delete everything matching the filter, looping until none is left.
    Raises if rows are still visible after MAX_DELETE_ROUNDS rounds."""
    removed = set()
    previous = None
    for _ in range(MAX_DELETE_ROUNDS):
        ids = [
            r["id"]
            for r in search.search(
                search_text="*", filter=flt, select=["id"], top=PAGE
            )
        ]
        if not ids:
            return len(removed)
        if set(ids) == previous:
            time.sleep(1)  # search results lag behind deletes
        previous = set(ids)
        delete_ids(ids)
        removed.update(ids)
    raise RuntimeError(f"delete incomplete after {MAX_DELETE_ROUNDS} rounds: {flt}")


def delete_document(doc_id):
    return _delete_where(f"doc_id eq '{doc_id}'")


def delete_unexpected(doc_id, expected_ids):
    """Delete every chunk of the document whose id is not in expected_ids
    (older versions, chunks written by an older id format, leftovers)."""
    removed = set()
    for _ in range(MAX_DELETE_ROUNDS):
        extras = [i for i, _ in existing_ids(doc_id) if i not in expected_ids]
        extras = [i for i in extras if i not in removed]
        if not extras:
            return len(removed)
        delete_ids(extras)
        removed.update(extras)
        time.sleep(1)
    raise RuntimeError(f"cleanup incomplete after {MAX_DELETE_ROUNDS} rounds: {doc_id}")


def index_blob(blob_name, data, still_current=None):
    """Index one PDF. still_current() must return True while `data` is still the
    latest version of the blob; it is checked before cleaning up and after writing."""
    doc_id = sha(blob_name)[:32]
    content_hash = sha(data)

    # Chunking is deterministic and cheap (no embedding calls), so do it first:
    # the exact set of chunk ids that a complete document must have is known.
    chunks = chunk_pdf(blob_name, data)
    if not chunks:
        return "failed: no text extracted"
    expected_ids = {
        f"{doc_id}__{content_hash[:8]}__{c['chunk_index']:05d}" for c in chunks
    }

    current_ids = {i for i, _ in existing_ids(doc_id)}
    if expected_ids <= current_ids:
        # The current version is complete. Only strays (if any) need removing.
        extras = current_ids - expected_ids
        if not extras:
            return "skipped"
        if still_current is not None and not still_current():
            return "stale: a newer version exists, nothing changed"
        removed = delete_unexpected(doc_id, expected_ids)
        return f"skipped (removed {removed} stray chunks)"

    vectors = embed_texts([c["text"] for c in chunks])

    docs = []
    for c, v in zip(chunks, vectors):
        docs.append(
            {
                "id": f"{doc_id}__{content_hash[:8]}__{c['chunk_index']:05d}",
                "doc_id": doc_id,
                "source": blob_name,
                "page": c["page"],
                "chunk_index": c["chunk_index"],
                "content_hash": content_hash,
                "text": c["text"],
                "embedding": v,
            }
        )
    for i in range(0, len(docs), BATCH):
        search.upload_documents(docs[i : i + BATCH])

    if still_current is not None and not still_current():
        delete_ids([d["id"] for d in docs])
        return "stale: a newer version exists, my chunks were discarded"

    removed = delete_unexpected(doc_id, expected_ids)
    return f"indexed {len(docs)} chunks (removed {removed} from other versions)"


def indexed_doc_ids():
    """All distinct doc_ids currently in the index."""
    return {r["doc_id"] for r in _scan(["doc_id"])}


def reconcile(blob_names):
    """Delete from the index every document whose blob no longer exists."""
    live_ids = {sha(name)[:32] for name in blob_names}
    removed = []
    for doc_id in indexed_doc_ids() - live_ids:
        count = delete_document(doc_id)
        removed.append((doc_id, count))
    return removed


if __name__ == "__main__":
    service = get_blob_service()
    container = service.get_container_client(os.environ["BLOB_CONTAINER"])

    summary = {"indexed": 0, "skipped": 0, "failed": 0, "deleted": 0}
    names = []
    for blob in container.list_blobs():
        names.append(blob.name)
        data = container.download_blob(blob.name).readall()
        try:
            status = index_blob(blob.name, data)
        except Exception as e:
            status = f"failed: {e}"
        print(f"{blob.name}: {status}")
        if status.startswith("indexed"):
            summary["indexed"] += 1
        elif status.startswith("skipped") or status.startswith("stale"):
            summary["skipped"] += 1
        else:
            summary["failed"] += 1

    for doc_id, count in reconcile(names):
        print(f"removed orphan {doc_id}: {count} chunks")
        summary["deleted"] += 1

    print(f"SUMMARY: {summary}")