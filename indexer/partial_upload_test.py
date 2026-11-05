import os
import sys
import time

from dotenv import load_dotenv

load_dotenv()

from chunker import chunk_pdf
from index_document import delete_document, existing_ids, index_blob, search, sha

NAME = "partial-test.pdf"
DIM = int(os.environ.get("EMBEDDING_DIMENSIONS") or 1536)

with open(sys.argv[1], "rb") as f:
    data = f.read()

doc_id = sha(NAME)[:32]
content_hash = sha(data)
delete_document(doc_id)
time.sleep(3)

chunks = chunk_pdf(NAME, data)
keep = max(1, len(chunks) // 2)
partial = [
    {
        "id": f"{doc_id}__{content_hash[:8]}__{c['chunk_index']:05d}",
        "doc_id": doc_id,
        "source": NAME,
        "page": c["page"],
        "chunk_index": c["chunk_index"],
        "content_hash": content_hash,
        "text": c["text"],
        "embedding": [0.001] * DIM,
    }
    for c in chunks[:keep]
]
search.upload_documents(partial)
time.sleep(8)
print(f"partial write: {keep} of {len(chunks)} chunks")

print("first run :", index_blob(NAME, data))
time.sleep(8)
found = len(existing_ids(doc_id))
print(f"chunks now: {found}, expected: {len(chunks)}")
print("second run:", index_blob(NAME, data))
print("OK" if found == len(chunks) else "FAILED: document is still incomplete")

for _ in range(3):
    print("cleanup, removed", delete_document(doc_id), "chunks")
    time.sleep(5)