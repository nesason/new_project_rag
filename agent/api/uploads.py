import os
import re
import uuid
from datetime import datetime, timedelta, timezone

from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError
from azure.data.tables import UpdateMode
from azure.storage.blob import BlobSasPermissions, generate_blob_sas

from . import blobs, jobs
from .store import table

STAGING = blobs.STAGING
MAX_BYTES = 100 * 1024 * 1024
SAS_MINUTES = 15
STAGED_TTL_MINUTES = int(os.environ.get("UPLOAD_TTL_MINUTES", "60"))
_ID = re.compile(r"^[0-9a-f]{32}$")
_ready = False


def _fresh(row) -> bool:
    created = datetime.fromisoformat(row["created"])
    return datetime.now(timezone.utc) - created <= timedelta(minutes=STAGED_TTL_MINUTES)


def validate_name(name: str) -> str:
    name = name.strip()
    bad = (
        not name.lower().endswith(".pdf")
        or len(name) > 200
        or any(c in name for c in '/\\#?')
        or any(ord(c) < 32 for c in name)
    )
    if bad:
        raise ValueError("Only .pdf files with a plain name are allowed")
    return name


def _container():
    global _ready
    c = blobs.service().get_container_client(STAGING)
    if not _ready:
        try:
            c.create_container()
        except ResourceExistsError:
            pass
        _ready = True
    return c


def _sas_url(blob_name: str) -> str:
    svc = blobs.service()
    now = datetime.now(timezone.utc)
    start = now - timedelta(minutes=5)  # tolerate clock skew
    expiry = now + timedelta(minutes=SAS_MINUTES)
    common = dict(
        account_name=svc.account_name,
        container_name=STAGING,
        blob_name=blob_name,
        permission=BlobSasPermissions(create=True, write=True),
        start=start,
        expiry=expiry,
    )
    key = getattr(getattr(svc, "credential", None), "account_key", None)
    if key:  # local: connection string
        token = generate_blob_sas(account_key=key, **common)
    else:  # cloud: managed identity -> user delegation SAS
        token = generate_blob_sas(
            user_delegation_key=svc.get_user_delegation_key(start, expiry), **common
        )
    return f"{svc.url.rstrip('/')}/{STAGING}/{blob_name}?{token}"


def create_upload(user_id: str, file_name: str, size: int) -> dict:
    name = validate_name(file_name)
    if size <= 0 or size > MAX_BYTES:
        raise ValueError("File size must be between 1 byte and 100 MB")
    upload_id = uuid.uuid4().hex
    _container()
    table("uploads").create_entity(
        {
            "PartitionKey": user_id,
            "RowKey": upload_id,
            "name": name,
            "size": size,
            "status": "pending",
            "created": datetime.now(timezone.utc).isoformat(),
        }
    )
    return {"upload_id": upload_id, "url": _sas_url(f"{upload_id}.pdf")}


def complete_upload(user_id: str, upload_id: str) -> dict:
    if not _ID.match(upload_id):
        raise LookupError("No such upload")
    try:
        row = table("uploads").get_entity(user_id, upload_id)
    except ResourceNotFoundError:
        raise LookupError("No such upload")
    result = {"upload_id": upload_id, "name": row["name"], "status": "staged"}
    if row["status"] == "staged":
        return result
    blob = _container().get_blob_client(f"{upload_id}.pdf")
    try:
        actual = blob.get_blob_properties().size
    except ResourceNotFoundError:
        raise ValueError("The upload did not reach storage")
    if actual != row["size"] or actual > MAX_BYTES:
        blob.delete_blob()
        raise ValueError("Uploaded size does not match; upload rejected")
    if blob.download_blob(offset=0, length=5).readall() != b"%PDF-":
        blob.delete_blob()
        raise ValueError("The file is not a PDF; upload rejected")
    table("uploads").update_entity(
        {"PartitionKey": user_id, "RowKey": upload_id, "status": "staged"},
        mode=UpdateMode.MERGE,
    )
    _supersede_older(user_id, upload_id, row["name"])
    return result


def _supersede_older(user_id: str, upload_id: str, name: str) -> None:
    """A newer upload with the same name replaces earlier staged ones (unless a job uses them)."""
    rows = table("uploads").query_entities(
        "PartitionKey eq @u and status eq 'staged'", parameters={"u": user_id}
    )
    for r in list(rows):
        if r["RowKey"] == upload_id or r["name"] != name:
            continue
        if jobs.active_for_upload(user_id, r["RowKey"]):
            continue
        try:
            _container().get_blob_client(f"{r['RowKey']}.pdf").delete_blob()
        except ResourceNotFoundError:
            pass
        table("uploads").update_entity(
            {"PartitionKey": user_id, "RowKey": r["RowKey"], "status": "superseded"},
            mode=UpdateMode.MERGE,
        )


def get_staged(user_id: str, upload_id: str):
    if not _ID.match(upload_id):
        return None
    try:
        row = table("uploads").get_entity(user_id, upload_id)
    except ResourceNotFoundError:
        return None
    if row["status"] != "staged" or not _fresh(row):
        return None
    return {"upload_id": upload_id, "name": row["name"], "size": row["size"]}


def list_staged(user_id: str, limit: int = 10) -> list[dict]:
    rows = table("uploads").query_entities(
        "PartitionKey eq @u and status eq 'staged'", parameters={"u": user_id}
    )
    rows = sorted((r for r in rows if _fresh(r)), key=lambda r: r["created"], reverse=True)[:limit]
    return [
        {"upload_id": r["RowKey"], "name": r["name"], "size": r["size"], "uploaded": r["created"]}
        for r in rows
    ]


def mark_used(user_id: str, upload_id: str) -> None:
    table("uploads").update_entity(
        {"PartitionKey": user_id, "RowKey": upload_id, "status": "used"},
        mode=UpdateMode.MERGE,
    )