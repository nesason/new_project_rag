import sys

from azure.search.documents.models import VectorizedQuery

from agent.api import retrieval

query = " ".join(sys.argv[1:]) or "מי ראש העירייה"
extra = {"dimensions": retrieval.DIMENSIONS} if retrieval.DIMENSIONS else {}
vector = (
    retrieval.client.embeddings.create(
        model=retrieval.EMBED_DEPLOYMENT, input=[query], **extra
    )
    .data[0]
    .embedding
)
rows = retrieval._search_client().search(
    search_text=None,
    vector_queries=[
        VectorizedQuery(vector=vector, k_nearest_neighbors=8, fields="embedding")
    ],
    select=["source", "page", "text"],
    top=8,
)
print(f"threshold = {retrieval.MIN_SIMILARITY}")
for r in rows:
    print(f"{r['@search.score']:.4f}  {r['source']} p{r['page']}  {r['text'][:100]!r}")