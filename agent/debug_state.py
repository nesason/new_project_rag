from dotenv import load_dotenv

from agent.api import blobs, store

load_dotenv()
user = "local-user"

print("--- uploads (id, status, name, size) ---")
uploads = list(store.table("uploads").query_entities("PartitionKey eq @u", parameters={"u": user}))
for r in sorted(uploads, key=lambda r: r["created"]):
    print(r["RowKey"][:8], r["status"], r["name"], r["size"])

print("--- jobs (id, type, file <- source, upload, status, error) ---")
rows = list(store.table("jobs").query_entities("PartitionKey eq @u", parameters={"u": user}))
for r in sorted(rows, key=lambda r: r["created"]):
    print(
        r["RowKey"][:8], r["type"], r["file"], "<-", r.get("source", ""),
        "| upload", (r.get("upload_id") or "")[:8], "|", r["status"], r.get("error", ""),
    )

print("--- documents/test-policy.pdf ---")
p = blobs._container().get_blob_client("test-policy.pdf").get_blob_properties()
print(p.size, p.last_modified, dict(p.metadata))