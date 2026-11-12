import json
import os
import re
import time
import uuid
from datetime import datetime, timezone

from azure.core.exceptions import ResourceNotFoundError
from azure.data.tables import TableServiceClient, UpdateMode
from azure.identity import DefaultAzureCredential

_SID = re.compile(r"^[0-9a-f]{32}$")
_service = None
_tables = {}


def _svc():
    global _service
    if _service is None:
        conn = os.environ.get("AZURE_STORAGE_CONNECTION_STRING")
        if conn:
            _service = TableServiceClient.from_connection_string(conn)
        else:
            account = os.environ["STORAGE_ACCOUNT_NAME"]
            _service = TableServiceClient(
                endpoint=f"https://{account}.table.core.windows.net",
                credential=DefaultAzureCredential(),
            )
    return _service


def _table(name):
    if name not in _tables:
        _tables[name] = _svc().create_table_if_not_exists(name)
    return _tables[name]


def create_session(user_id: str) -> str:
    sid = uuid.uuid4().hex
    _table("sessions").create_entity(
        {
            "PartitionKey": user_id,
            "RowKey": sid,
            "title": "New chat",
            "created": datetime.now(timezone.utc).isoformat(),
        }
    )
    return sid


def session_exists(user_id: str, sid: str) -> bool:
    if not _SID.match(sid):
        return False
    try:
        _table("sessions").get_entity(user_id, sid)
        return True
    except ResourceNotFoundError:
        return False


def set_title(user_id: str, sid: str, title: str) -> None:
    _table("sessions").update_entity(
        {"PartitionKey": user_id, "RowKey": sid, "title": title},
        mode=UpdateMode.MERGE,
    )


def add_message(sid: str, role: str, content: str, sources: list | None = None) -> None:
    _table("messages").create_entity(
        {
            "PartitionKey": sid,
            "RowKey": f"{time.time_ns():020d}",
            "role": role,
            "content": content,
            "sources": json.dumps(sources or [], ensure_ascii=False),
        }
    )


def get_messages(sid: str, limit: int = 40) -> list[dict]:
    rows = _table("messages").query_entities(
        "PartitionKey eq @s", parameters={"s": sid}
    )
    msgs = [
        {
            "role": r["role"],
            "content": r["content"],
            "sources": json.loads(r.get("sources") or "[]"),
        }
        for r in rows
    ]
    return msgs[-limit:]


def table(name):
    return _table(name)