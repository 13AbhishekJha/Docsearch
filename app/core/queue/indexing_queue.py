"""
app/core/queue/indexing_queue.py  —  Async document indexing queue.

Default (ASYNC_INDEXING=false): writes are synchronous — document is
searchable immediately after the API returns 201.

With ASYNC_INDEXING=true: the write is queued and a background daemon
thread drains the queue.  Document may take up to a few seconds to
appear in search results.

Production upgrade path
───────────────────────
Replace this in-process queue with Celery + Redis broker:

    @celery.task(bind=True, max_retries=3, default_retry_delay=5)
    def index_document_task(self, doc, tenant_id): ...

Benefits: persistent (survives restarts), distributed workers,
retry with backoff, dead-letter queue, Flower monitoring.
"""
import queue
import threading
from typing import Callable

from app.config import Config

# Task shape: {"operation": "index"|"delete", "doc"?: dict, "doc_id"?: str, "tenant_id": str}
_queue: queue.Queue = queue.Queue(maxsize=Config.QUEUE_MAX_SIZE)

# Registry of handler functions, set by the service layer on startup
_handlers: dict[str, Callable] = {}


def register_handler(operation: str, fn: Callable) -> None:
    """Register a callable for a given operation name."""
    _handlers[operation] = fn


def enqueue(task: dict) -> None:
    """Push a task onto the queue (non-blocking; raises queue.Full if full)."""
    _queue.put_nowait(task)


def _worker_loop() -> None:
    while True:
        try:
            task = _queue.get(timeout=5)
            op   = task.get("operation")
            fn   = _handlers.get(op)
            if fn:
                fn(task)
            else:
                print(f"[Queue] Unknown operation: {op}")
            _queue.task_done()
        except queue.Empty:
            continue
        except Exception as exc:
            print(f"[Queue] Worker error: {exc}")


def start_worker() -> threading.Thread:
    """Start the background worker daemon thread."""
    t = threading.Thread(target=_worker_loop, daemon=True, name="index-worker")
    t.start()
    return t
