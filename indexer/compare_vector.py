from dotenv import load_dotenv

load_dotenv()

from azure.search.documents.models import VectorizedQuery

from clients import get_search_client
from embedder import DEPLOYMENT, client

QUERIES = [
    # Letter about school transport (clean Hebrew text layer)
    "הסעות תלמידים בבתי ספר יסודיים",
    "בטיחות ילדים בתחבורה ציבורית",
    "הפסקת ההסעות ביישוב",
    # Operating-systems course, Hebrew wording
    "מה ההבדל בין תהליך לחוט ריצה",
    "למה מערכת ההפעלה עוברת בין משימות על המעבד",
    "איך תוכנה מבקשת מהליבה לקרוא קובץ",
    "מה זה מעגלי הרשאה במעבד",
    "איך מריצים פקודות אוטומטית באמצעות סקריפט",
    # Same topics with English terms
    "Process Thread Scheduler",
    "Context Switch between threads",
    "WinAPI CreateFile ReadFile Handle",
    "Powershell cmdlets Get-Process",
]

INDEXES = [
    ("documents-index", None),  # 1536 dimensions (model default)
    ("documents-index-v2", 768),
]

TOP = 5


def embed(text, dims):
    extra = {"dimensions": dims} if dims else {}
    response = client.embeddings.create(model=DEPLOYMENT, input=[text], **extra)
    return response.data[0].embedding


lines = []
summary = []
for q in QUERIES:
    lines.append("=" * 70)
    lines.append(f"QUERY: {q}")
    tops = []
    for index_name, dims in INDEXES:
        search = get_search_client(index_name)
        vq = VectorizedQuery(
            vector=embed(q, dims), k_nearest_neighbors=TOP, fields="embedding"
        )
        # Vector-only: no keyword search, so only embedding quality matters.
        results = list(
            search.search(
                search_text=None,
                vector_queries=[vq],
                select=["source", "page", "text"],
                top=TOP,
            )
        )
        lines.append(f"--- {index_name} (vector only) ---")
        for r in results:
            snippet = r["text"].replace("\n", " ")[:160]
            lines.append(
                f"  {r['@search.score']:.4f}  {r['source']} p.{r['page']}  {snippet}"
            )
        scores = [r["@search.score"] for r in results]
        tops.append(f"{index_name}: best {max(scores):.4f}, 5th {min(scores):.4f}")
    summary.append(f"{q}\n    " + "\n    ".join(tops))

lines.append("=" * 70)
lines.append("SCORE SUMMARY (best and 5th result per query)")
lines.extend(summary)

with open("indexer/out_compare_vector.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
print("written to indexer/out_compare_vector.txt")