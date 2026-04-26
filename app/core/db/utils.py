"""
app/core/db/utils.py  —  Small utilities shared across DB modules.
"""
import uuid
from datetime import datetime, timezone


def new_id() -> str:
    """Generate a new UUID4 string."""
    return str(uuid.uuid4())


def now_iso() -> str:
    """Current UTC time as ISO-8601 string."""
    return datetime.now(timezone.utc).isoformat()
