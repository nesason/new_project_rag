from dotenv import load_dotenv

load_dotenv()

from clients import get_search_client

search = get_search_client()
PAGE = 1000

counts = {}
hashes = {}
skip = 0
while True:
    page = list(
        search.search(
            search_text="*",
            select=["doc_id", "source", "content_hash"],
            top=PAGE,
            skip=skip,
        )
    )
    for r in page:
        key = (r["doc_id"][:8], r["source"])
        counts[key] = counts.get(key, 0) + 1
        hashes.setdefault(key, set()).add(r["content_hash"])
    if len(page) < PAGE:
        break
    skip += PAGE

print("total:", sum(counts.values()))
for (doc, source), n in counts.items():
    versions = len(hashes[(doc, source)])
    flag = "" if versions == 1 else "   <-- MIXED VERSIONS"
    print(f"{doc}  {n} chunks  {versions} version(s)  {source}{flag}")