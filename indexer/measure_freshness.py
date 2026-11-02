import sys
import time

from dotenv import load_dotenv

load_dotenv()

import os

from clients import get_blob_service
from index_document import search, sha

path = sys.argv[1]
name = f"freshness-{int(time.time())}.pdf"
doc_id = sha(name)[:32]


def chunks_in_index():
    rows = search.search(
        search_text="*", filter=f"doc_id eq '{doc_id}'", select=["id"], top=1000
    )
    return len(list(rows))


def wait_until(predicate, timeout=300):
    start = time.time()
    while time.time() - start < timeout:
        if predicate():
            return time.time() - start
        time.sleep(2)
    return None


container = get_blob_service().get_container_client(os.environ["BLOB_CONTAINER"])
with open(path, "rb") as f:
    data = f.read()

container.upload_blob(name, data, overwrite=True)
t_up = wait_until(lambda: chunks_in_index() > 0)
print(f"upload -> searchable: {t_up and round(t_up, 1)} s")

container.delete_blob(name)
t_del = wait_until(lambda: chunks_in_index() == 0)
print(f"delete -> gone from index: {t_del and round(t_del, 1)} s")