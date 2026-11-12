import logging
import os

from azure.core.credentials import AzureKeyCredential
from azure.identity import DefaultAzureCredential
from azure.search.documents import SearchClient
from azure.search.documents.models import VectorizedQuery
from dotenv import load_dotenv

from .llm import client

load_dotenv()
log = logging.getLogger("agent")

TOP_K = 5
# Calibrated on vector-only queries (text-embedding-3-small, 1536 and 768 dims):
# weakest relevant question ~0.65, strongest unrelated question ~0.61.
MIN_SIMILARITY = float(os.environ.get("MIN_SIMILARITY", "0.64"))
EMBED_DEPLOYMENT = os.environ["AZURE_OPENAI_EMBEDDING_DEPLOYMENT"]
DIMENSIONS = (
    int(os.environ["EMBEDDING_DIMENSIONS"]) if os.environ.get("EMBEDDING_DIMENSIONS") else None
)
_search = None


def _search_client() -> SearchClient:
    global _search
    if _search is None:
        key = os.environ.get("AZURE_SEARCH_KEY")
        _search = SearchClient(
            endpoint=os.environ["AZURE_SEARCH_ENDPOINT"],
            index_name=os.environ["AZURE_SEARCH_INDEX"],
            credential=AzureKeyCredential(key) if key else DefaultAzureCredential(),
        )
    return _search


def search_chunks(query: str, source: str | None = None) -> list[dict]:
    """Vector search.

    Without `source`, only chunks above MIN_SIMILARITY are returned (the library-wide
    "is there anything relevant?" gate). When the user named a file the search is
    restricted to it and not gated: the model must answer only if the excerpts do.
    """
    extra = {"dimensions": DIMENSIONS} if DIMENSIONS else {}
    vector = (
        client.embeddings.create(model=EMBED_DEPLOYMENT, input=[query], **extra)
        .data[0]
        .embedding
    )
    kwargs = {}
    if source:
        kwargs["filter"] = "source eq '" + source.replace("'", "''") + "'"
    rows = list(
        _search_client().search(
            search_text=None,
            vector_queries=[
                VectorizedQuery(vector=vector, k_nearest_neighbors=TOP_K, fields="embedding")
            ],
            select=["source", "page", "text"],
            top=TOP_K,
            **kwargs,
        )
    )
    threshold = 0.0 if source else MIN_SIMILARITY
    log.info(
        "search q=%r source=%r threshold=%s scores=%s",
        query, source, threshold, [round(r["@search.score"], 3) for r in rows],
    )
    return [
        {
            "source": r["source"],
            "page": r["page"],
            "text": r["text"],
            "score": round(r["@search.score"], 4),
        }
        for r in rows
        if r["@search.score"] >= threshold
    ]