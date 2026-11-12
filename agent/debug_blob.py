import io
import sys

from dotenv import load_dotenv
from pypdf import PdfReader

from agent.api import blobs

load_dotenv()
name = " ".join(sys.argv[1:]) or "test-policy.pdf"
b = blobs._container().get_blob_client(name)
if not b.exists():
    print("NOT in documents:", name)
    print("files in documents:", [f["name"] for f in blobs.list_files()])
else:
    p = b.get_blob_properties()
    print("size", p.size, "| last_modified", p.last_modified, "| metadata", dict(p.metadata))
    text = PdfReader(io.BytesIO(b.download_blob().readall())).pages[0].extract_text()
    print("--- page 1 ---")
    print(text[:500])
staging = blobs.service().get_container_client(blobs.STAGING)
print("staging blobs:", [x.name for x in staging.list_blobs()])