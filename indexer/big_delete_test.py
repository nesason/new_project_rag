import time

from dotenv import load_dotenv

load_dotenv()

from index_document import PAGE, delete_document, search, sha

N = 1200
NAME = "big-delete-test.pdf"
doc_id = sha(NAME)[:32]


def count():
    total, skip = 0, 0
    while True:
        page = list(
            search.search(
                search_text="*",
                filter=f"doc_id eq '{doc_id}'",
                select=["id"],
                top=PAGE,
                skip=skip,
            )
        )
        total += len(page)
        if len(page) < PAGE:
            return total
        skip += PAGE


docs = [
    {
        "id": f"{doc_id}__fake__{i:05d}",
        "doc_id": doc_id,
        "source": NAME,
        "page": 1,
        "chunk_index": i,
        "content_hash": "fakehash",
        "text": f"fake chunk {i}",
        "embedding": [0.001] * 1536,
    }
    for i in range(N)
]
for i in range(0, N, 500):
    search.upload_documents(docs[i : i + 500])

time.sleep(8)
print("written:", N, "visible:", count())

print("deleted:", delete_document(doc_id))
time.sleep(8)
left = count()
print("left after delete:", left)
print("OK" if left == 0 else "FAILED: chunks remain")