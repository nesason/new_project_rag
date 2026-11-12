import os

from azure.core.exceptions import ResourceExistsError, ResourceNotFoundError
from azure.identity import DefaultAzureCredential
from azure.storage.blob import BlobServiceClient, ContentSettings

STAGING = "staging"
_service = None


def _svc() -> BlobServiceClient:
    global _service
    if _service is None:
        conn = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")
        if conn:
            _service = BlobServiceClient.from_connection_string(conn)
        else:
            account = os.environ["STORAGE_ACCOUNT_NAME"]
            _service = BlobServiceClient(
                account_url=f"https://{account}.blob.core.windows.net",
                credential=DefaultAzureCredential(),
            )
    return _service


def _container():
    return _svc().get_container_client(os.environ["BLOB_CONTAINER"])


def service() -> BlobServiceClient:
    return _svc()


def list_files(limit: int = 5000) -> list[dict]:
    out = []
    for b in _container().list_blobs():
        if not b.name.lower().endswith(".pdf"):
            continue
        out.append(
            {
                "name": b.name,
                "size": b.size,
                "last_modified": b.last_modified.isoformat(),
            }
        )
        if len(out) >= limit:
            break
    return out


def delete_file(name: str) -> None:
    """Idempotent: deleting a file that is already gone is not an error."""
    try:
        _container().delete_blob(name)
    except ResourceNotFoundError:
        pass


def _metadata(blob) -> dict:
    try:
        return blob.get_blob_properties().metadata or {}
    except ResourceNotFoundError:
        return {}

def owner_of(name: str) -> str | None:
    return _metadata(_container().get_blob_client(name)).get("owner")


def file_exists(name: str) -> bool:
    return _container().get_blob_client(name).exists()

def promote_upload(
    job_id: str, user_id: str, upload_id: str, target: str, overwrite: bool
) -> None:
    """Move a staged upload into the library. Safe to run again after a partial failure."""
    staged = _svc().get_blob_client(STAGING, f"{upload_id}.pdf")
    dest = _container().get_blob_client(target)
    try:
        data = staged.download_blob().readall()
    except ResourceNotFoundError:
        if _metadata(dest).get("job_id") == job_id:
            return  # an earlier attempt already finished the copy
        raise RuntimeError("The staged upload no longer exists")
    metadata = {"job_id": job_id, "owner": user_id}
    if overwrite:
        previous_owner = _metadata(dest).get("owner")
        if previous_owner:
            metadata["owner"] = previous_owner
    try:
        dest.upload_blob(
            data,
            overwrite=overwrite,
            metadata=metadata,
            content_settings=ContentSettings(content_type="application/pdf"),
        )
    except ResourceExistsError:
        if _metadata(dest).get("job_id") != job_id:
            raise RuntimeError("A file with this name already exists")
    try:
        staged.delete_blob()
    except ResourceNotFoundError:
        pass