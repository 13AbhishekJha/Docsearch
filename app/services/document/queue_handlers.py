"""
app/services/document/queue_handlers.py  —  Async queue task handlers.

Called by the background worker thread in app/core/queue/indexing_queue.py
when ASYNC_INDEXING=true.  Registered on app startup via register_handler().
"""
from app.core.queue import register_handler
from .writer import insert_document, soft_delete_document


def _handle_index(task: dict) -> None:
    insert_document(task["doc"], task["tenant_id"])


def _handle_delete(task: dict) -> None:
    soft_delete_document(task["doc_id"], task["tenant_id"])


def register_all() -> None:
    """Call once at application startup to wire up the queue handlers."""
    register_handler("index",  _handle_index)
    register_handler("delete", _handle_delete)
