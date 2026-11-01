import base64
import json
import logging
import os
from urllib.parse import unquote

import azure.functions as func
from azure.core.exceptions import ResourceNotFoundError

from clients import get_blob_service
from index_document import delete_document, index_blob, sha

app = func.FunctionApp()

CONTAINER = os.environ.get("BLOB_CONTAINER", "documents")
PREFIX = f"/blobServices/default/containers/{CONTAINER}/blobs/"


def _container_client():
    return get_blob_service().get_container_client(CONTAINER)


def _parse_body(raw: bytes):
    """Event Grid messages may arrive as raw JSON or as Base64."""
    text = raw.decode("utf-8-sig").strip()
    try:
        return json.loads(text)
    except json.JSONDecodeError:
        logging.info("Body is not plain JSON, trying Base64")
        return json.loads(base64.b64decode(text).decode("utf-8-sig"))


def _is_current(blob, etag):
    try:
        return blob.get_blob_properties().etag == etag
    except ResourceNotFoundError:
        return False


def _handle_event(event):
    subject = event.get("subject", "")
    if not subject.startswith(PREFIX):
        logging.info("Ignoring event outside container: %s", subject)
        return

    name = unquote(subject[len(PREFIX):])
    if not name.lower().endswith(".pdf"):
        logging.info("Ignoring non-PDF: %s", name)
        return

    event_type = event.get("eventType", "")
    blob = _container_client().get_blob_client(name)

    if event_type == "Microsoft.Storage.BlobCreated":
        try:
            downloader = blob.download_blob()
        except ResourceNotFoundError:
            logging.info("Blob already gone, skipping stale create: %s", name)
            return
        data = downloader.readall()
        etag = downloader.properties.etag
        status = index_blob(name, data, still_current=lambda: _is_current(blob, etag))
        logging.info("%s: %s", name, status)
        if status.startswith("failed"):
            raise RuntimeError(f"{name}: {status}")

    elif event_type == "Microsoft.Storage.BlobDeleted":
        if blob.exists():
            logging.info("Blob exists again, skipping stale delete: %s", name)
            return
        removed = delete_document(sha(name)[:32])
        logging.info("%s: removed %d chunks", name, removed)

    else:
        logging.info("Ignoring event type %s", event_type)


@app.queue_trigger(
    arg_name="msg",
    queue_name="blob-event-netanel",
    connection="AzureWebJobsStorage",
)
def process_blob_event(msg: func.QueueMessage):
    payload = _parse_body(msg.get_body())
    events = payload if isinstance(payload, list) else [payload]
    for event in events:
        _handle_event(event)