import os

from . import blobs


def is_admin(user_id: str) -> bool:
    admins = {a.strip() for a in os.environ.get("ADMIN_USER_IDS", "").split(",") if a.strip()}
    return user_id in admins


def can_modify(user_id: str, file: str) -> bool:
    """Admins may modify anything; others only files they added (blob metadata 'owner')."""
    if is_admin(user_id):
        return True
    return blobs.owner_of(file) == user_id