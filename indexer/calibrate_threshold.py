from dotenv import load_dotenv

load_dotenv()

from azure.search.documents.models import VectorizedQuery

from clients import get_search_client
from embedder import DEPLOYMENT, client

# (query, substring expected in the file name of the top result)
POSITIVE = [
    ("הסעות תלמידים בבתי ספר יסודיים", "הסעות"),
    ("בטיחות ילדים בתחבורה ציבורית", "הסעות"),
    ("הפסקת ההסעות ביישוב", "הסעות"),
    ("ילדי שכונות הר שמואל וגבעון הליכה בחורף", "הסעות"),
    ("מי ערב לבטחון התלמידים בדרך לבית הספר", "הסעות"),
    ("Process Thread Scheduler", "מערכת הפעלה"),
    ("Context Switch between threads", "מערכת הפעלה"),
    ("WinAPI CreateFile ReadFile Handle", "מערכת הפעלה"),
    ("Powershell cmdlets Get-Process", "מערכת הפעלה"),
    ("Protected Mode Ring 0 Kernel Userland", "מערכת הפעלה"),
]

# Questions with no connection to the documents at all.
NEGATIVE = [
    "מתכון לעוגת שוקולד",
    "תחזית מזג האוויר בירושלים מחר",
    "מחיר מניית אפל היום",
    "קבוצת הכדורגל שזכתה באליפות",
    "recipe for banana bread",
    "who won the world cup in 2018",
    "how to change a car tire",
]

# Topics the course covers, but whose Hebrew text is not in the index (no OCR).
KNOWN_GAPS = [
    "מה ההבדל בין תהליך לחוט ריצה",
    "למה מערכת ההפעלה עוברת בין משימות על המעבד",
    "איך תוכנה מבקשת מהליבה לקרוא קובץ",
    "מה זה מעגלי הרשאה במעבד",
    "איך מריצים פקודות אוטומטית באמצעות סקריפט",
]

INDEXES = [("documents-index", None), ("documents-index-v2", 768)]


def top1(search, query, dims):
    extra = {"dimensions": dims} if dims else {}
    vec = client.embeddings.create(model=DEPLOYMENT, input=[query], **extra).data[0].embedding
    vq = VectorizedQuery(vector=vec, k_nearest_neighbors=3, fields="embedding")
    rows = list(
        search.search(
            search_text=None, vector_queries=[vq], select=["source"], top=1
        )
    )
    return rows[0]["@search.score"], rows[0]["source"]


lines = []
for index_name, dims in INDEXES:
    search = get_search_client(index_name)
    lines.append("=" * 70)
    lines.append(index_name)

    ok_scores, bad_pos = [], 0
    for q, expected in POSITIVE:
        score, source = top1(search, q, dims)
        matched = expected in source
        if matched:
            ok_scores.append(score)
        else:
            bad_pos += 1
        lines.append(f"  POS  {score:.4f}  {'OK ' if matched else 'MISS'}  {q}  ->  {source}")

    neg_scores = []
    for q in NEGATIVE:
        score, source = top1(search, q, dims)
        neg_scores.append(score)
        lines.append(f"  NEG  {score:.4f}  {q}  ->  {source}")

    gap_scores = []
    for q in KNOWN_GAPS:
        score, source = top1(search, q, dims)
        gap_scores.append(score)
        lines.append(f"  GAP  {score:.4f}  {q}  ->  {source}")

    low_pos = min(ok_scores) if ok_scores else None
    high_neg = max(neg_scores)
    high_gap = max(gap_scores)

    print(f"[{index_name}]")
    print(f"  positives found in the right file: {len(ok_scores)}/{len(POSITIVE)}")
    print(f"  lowest correct positive: {low_pos and round(low_pos, 4)}")
    print(f"  highest unrelated (NEG): {round(high_neg, 4)}")
    print(f"  highest known gap (GAP): {round(high_gap, 4)}")
    ceiling = max(high_neg, high_gap)
    if low_pos is not None and low_pos > ceiling:
        print(f"  clean separation; midpoint candidate: {round((low_pos + ceiling) / 2, 4)}")
    else:
        print("  OVERLAP: a single threshold does not separate the groups")

with open("indexer/out_calibration.txt", "w", encoding="utf-8") as f:
    f.write("\n".join(lines))
print("details written to indexer/out_calibration.txt")