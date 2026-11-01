import sys
import threading
import time

from dotenv import load_dotenv

load_dotenv()

from index_document import delete_document, existing_ids, index_blob, sha

NAME = "race-test.pdf"
state = {"current": None}


def run(label, path, delay, publish):
    time.sleep(delay)
    if publish:
        state["current"] = path  # simulates the new version being uploaded
    with open(path, "rb") as f:
        data = f.read()
    try:
        print(label, "->", index_blob(NAME, data, still_current=lambda: state["current"] == path))
    except Exception as e:
        print(label, "failed:", e)


if __name__ == "__main__":
    path_old, path_new = sys.argv[1], sys.argv[2]
    doc_id = sha(NAME)[:32]
    delete_document(doc_id)
    time.sleep(3)

    state["current"] = path_old
    t1 = threading.Thread(target=run, args=("OLD", path_old, 0, False))
    t2 = threading.Thread(target=run, args=("NEW", path_new, 3, True))
    t1.start()
    t2.start()
    t1.join()
    t2.join()

    time.sleep(8)  # let Azure AI Search make the last writes visible

    rows = existing_ids(doc_id)
    hashes = {h for _, h in rows}
    with open(path_old, "rb") as f:
        h_old = sha(f.read())[:8]
    with open(path_new, "rb") as f:
        h_new = sha(f.read())[:8]

    print(f"RESULT: {len(rows)} chunks, {len(hashes)} distinct version(s)")
    print("hash OLD:", h_old, " hash NEW (should win):", h_new)
    print("hashes in index:", sorted(h[:8] for h in hashes))
    if h_new not in {h[:8] for h in hashes}:
        print("STALE: the newest version is not in the index")
    if len(hashes) > 1:
        print("MIXED DOCUMENT")

    for _ in range(3):
        print("cleanup, removed", delete_document(doc_id), "chunks")
        time.sleep(5)