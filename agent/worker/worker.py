import json
import logging
import time

from azure.core.exceptions import ResourceModifiedError
from dotenv import load_dotenv

from agent.api import blobs, jobs, permissions, uploads
load_dotenv()
log = logging.getLogger("worker")

MAX_ATTEMPTS = 5
VISIBILITY_TIMEOUT = 60
POLL_SECONDS = 5


def run(job) -> None:
    kind = job["type"]
    if kind in ("delete", "replace"):
        if not permissions.can_modify(job["PartitionKey"], job["file"]):
            raise PermissionError("The user is not allowed to change this file")
    if kind == "replace" and not blobs.file_exists(job["file"]):
        raise RuntimeError("The file to replace no longer exists")
    if kind == "delete":
        blobs.delete_file(job["file"])  # idempotent
    elif kind in ("add", "replace"):
        user_id, upload_id = job["PartitionKey"], job["upload_id"]
        blobs.promote_upload(
            job["RowKey"], user_id, upload_id, job["file"], overwrite=(kind == "replace")
        )
        uploads.mark_used(user_id, upload_id)
    else:
        raise ValueError(f"unknown job type: {kind}")


def handle(msg) -> bool:
    """Process one queue message. Returns True when it can be deleted."""
    body = json.loads(msg.content)
    user_id, job_id = body["user_id"], body["job_id"]
    job = jobs.get_job(user_id, job_id)
    if job is None or job["status"] in jobs.TERMINAL:
        return True  # duplicate or stale delivery
    attempt = msg.dequeue_count
    try:
        jobs.transition(job, "running", attempts=attempt)
    except ResourceModifiedError:
        return False  # someone else touched it; look again on redelivery
    try:
        run(job)
    except Exception as exc:
        log.exception("job %s failed (attempt %s)", job_id, attempt)
        fresh = jobs.get_job(user_id, job_id)
        if attempt >= MAX_ATTEMPTS or isinstance(exc, PermissionError):
            jobs.transition(fresh, "failed", error=str(exc)[:500])
            return True
        jobs.transition(fresh, "queued", error=str(exc)[:500])
        return False  # message reappears after the visibility timeout
    jobs.transition(jobs.get_job(user_id, job_id), "succeeded", error="")
    return True


def main() -> None:
    logging.basicConfig(level=logging.INFO)
    q = jobs.queue()
    log.info("worker started")
    while True:
        got = False
        for msg in q.receive_messages(
            messages_per_page=1, visibility_timeout=VISIBILITY_TIMEOUT
        ):
            got = True
            try:
                if handle(msg):
                    q.delete_message(msg)
            except Exception:
                log.exception("unhandled error; message left for retry")
        if not got:
            time.sleep(POLL_SECONDS)


if __name__ == "__main__":
    main()