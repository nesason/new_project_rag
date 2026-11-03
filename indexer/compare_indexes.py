from dotenv import load_dotenv

load_dotenv()

from azure.search.documents.models import VectorizedQuery

from clients import get_search_client
from embedder import DEPLOYMENT, client

# Edit these: questions your documents can actually answer.
QUERIES = [
    # Letter about school transport (clean Hebrew text layer)
    "הסעות תלמידים בבתי ספר יסודיים",
    "בטיחות ילדים בתחבורה ציבורית",
    "הפסקת ההסעות ביישוב",
    # Operating-systems course, Hebrew wording (tests whether the body is searchable)
    "מה ההבדל בין תהליך לחוט ריצה",
    "למה מערכת ההפעלה עוברת בין משימות על המעבד",
    "איך תוכנה מבקשת מהליבה לקרוא קובץ",
    "מה זה מעגלי הרשאה במעבד",
    "איך מריצים פקודות אוטומטית באמצעות סקריפט",
    # Same topics with the English terms that do appear in the text layer
    "Process Thread Scheduler",
    "Context Switch between threads",
    "WinAPI CreateFile ReadFile Handle",
    "Powershell cmdlets Get-Process",
]

INDEXES = [
    ("documents-index", None),  # 1536-dimension index, default model size
    ("documents-index-v2", 768),
]

TOP = 5


def embed(text, dims):
    extra = {"dimensions": dims} if dims else {}
    return client.embeddings.create(model=DEPLOYMENT, input=[text], **extra).data[0].embedding


lines = []
for q in QUERIES:
    lines.append("=" * 70)
    lines.append(f"QUERY: {q}")
    for index_name, dims in INDEXES:
        search = get_search_client(index_name)
        vq = VectorizedQuery(
            vector=embed(q, dims), k_nearest_neighbors=TOP, fields="embedding"
        )
        results = search.search(
            search_text=q,
            vector_queries=[vq],
            select=["source", "page", "text"],
            top=TOP,
        )
        lines.append(f"--- {index_name} ---")
        for r in results:
            snippet = r["text"].replace("\n", " ")[:160]
            lines.append(f"  {r['@search.score']:.4f}  {r['source']} p.{r['page']}  {snippet}")

with open("indexer/out_compare_indexes.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
print("written to indexer/out_compare_indexes.txt")