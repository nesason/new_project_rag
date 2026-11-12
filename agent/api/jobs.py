import json
import os
import re
import uuid
from datetime import datetime, timezone

from azure.core import MatchConditions
from azure.core.exceptions import (
    ResourceExistsError,
    ResourceModifiedError,
    ResourceNotFoundError,
)
from azure.data.tables import UpdateMode
from azure.identity import DefaultAzureCredential
from azure.storage.queue import QueueClient

from .store import table

QUEUE_NAME = "agent-jobs"
CONFIRM_TTL_SECONDS = 15 * 60
TERMINAL = ("succeeded", "failed", "cancelled")
ACTIVE = ("awaiting_confirmation", "queued", "running")
_ID = re.compile(r"^[0-9a-f]{32}$")
_queue = None


class JobStateError(Exception):
    def __init__(self, code: int, message: str):
        super().__init__(message)
        self.code = code


def _now() -> str:
    return datetime.now(timezone.utc).isoformat()


def queue() -> QueueClient:
    global _queue
    if _queue is None:
        conn = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")
        if conn:
            q = QueueClient.from_connection_string(conn, QUEUE_NAME)
        else:
            account = os.environ["STORAGE_ACCOUNT_NAME"]
            q = QueueClient(
                account_url=f"https://{account}.queue.core.windows.net",
                queue_name=QUEUE_NAME,
                credential=DefaultAzureCredential(),
            )
        try:
            q.create_queue()
        except ResourceExistsError:
            pass
        _queue = q
    return _queue


def enqueue(user_id: str, job_id: str) -> None:
    queue().send_message(json.dumps({"user_id": user_id, "job_id": job_id}))


def create_job(
    user_id: str, kind: str, file: str, upload_id: str = "", source: str = ""
) -> dict:
    entity = {
        "PartitionKey": user_id,
        "RowKey": uuid.uuid4().hex,
        "type": kind,
        "file": file,
        "status": "awaiting_confirmation",
        "created": _now(),
        "updated": _now(),
        "error": "",
        "attempts": 0,
        "upload_id": upload_id,
        "source": source,
    }
    table("jobs").create_entity(entity)
    return entity


def get_job(user_id: str, job_id: str):
    if not _ID.match(job_id):
        return None
    try:
        return table("jobs").get_entity(user_id, job_id)
    except ResourceNotFoundError:
        return None


def list_jobs(user_id: str, limit: int = 10) -> list[dict]:
    rows = table("jobs").query_entities("PartitionKey eq @u", parameters={"u": user_id})
    rows = sorted(rows, key=lambda r: r["created"], reverse=True)
    return [public(r) for r in rows[:limit]]


def public(e) -> dict:
    return {
        "id": e["RowKey"],
        "type": e["type"],
        "file": e["file"],
        "status": e["status"],
        "error": e.get("error", ""),
        "source": e.get("source", ""),
        "created": e["created"],
    }


def transition(entity, new_status: str, **fields) -> None:
    """Conditional update: raises ResourceModifiedError if the job changed meanwhile."""
    changes = {
        "PartitionKey": entity["PartitionKey"],
        "RowKey": entity["RowKey"],
        "status": new_status,
        "updated": _now(),
        **fields,
    }
    table("jobs").update_entity(
        changes,
        mode=UpdateMode.MERGE,
        etag=entity.metadata["etag"],
        match_condition=MatchConditions.IfNotModified,
    )


def _age_seconds(job) -> float:
    return (datetime.now(timezone.utc) - datetime.fromisoformat(job["created"])).total_seconds()


def confirm(user_id: str, job_id: str) -> dict:
    job = get_job(user_id, job_id)
    if job is None:
        raise JobStateError(404, "No such job")
    if job["status"] != "awaiting_confirmation":
        raise JobStateError(409, "Job is not awaiting confirmation")
    if _age_seconds(job) > CONFIRM_TTL_SECONDS:
        try:
            transition(job, "cancelled", error="confirmation expired")
        except ResourceModifiedError:
            pass
        raise JobStateError(410, "Confirmation expired; ask the agent again")
    try:
        transition(job, "queued")  # only one concurrent confirm can win
    except ResourceModifiedError:
        raise JobStateError(409, "Job changed; refresh")
    try:
        enqueue(user_id, job_id)
    except Exception:
        fresh = get_job(user_id, job_id)
        if fresh is not None:
            transition(fresh, "awaiting_confirmation", error="could not enqueue")
        raise JobStateError(503, "Could not queue the job; try again")
    return public(get_job(user_id, job_id))


def cancel(user_id: str, job_id: str) -> dict:
    job = get_job(user_id, job_id)
    if job is None:
        raise JobStateError(404, "No such job")
    if job["status"] != "awaiting_confirmation":
        raise JobStateError(409, "Only a job awaiting confirmation can be cancelled")
    try:
        transition(job, "cancelled")
    except ResourceModifiedError:
        raise JobStateError(409, "Job changed; refresh")
    return public(get_job(user_id, job_id))
def _is_active(row) -> bool:
    """Queued/running jobs are active; a confirmation request is active only until it expires."""
    if row["status"] in ("queued", "running"):
        return True
    return row["status"] == "awaiting_confirmation" and _age_seconds(row) <= CONFIRM_TTL_SECONDS

def active_for_file(file: str) -> bool:
    """True if any user has an unfinished job on this file (cross-partition scan)."""
    return any(
        r["file"] == file and _is_active(r) for r in table("jobs").list_entities()
    )


def active_for_upload(user_id: str, upload_id: str) -> bool:
    rows = table("jobs").query_entities("PartitionKey eq @u", parameters={"u": user_id})
    return any(r.get("upload_id") == upload_id and _is_active(r) for r in rows)


