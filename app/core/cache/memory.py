"""
app/core/cache/memory.py  —  Thread-safe in-process LRU + TTL cache.

Used when REDIS_URL is not set (tests / local dev).
Not shared between Gunicorn workers — use Redis in production.
"""
import time
import threading
from collections import OrderedDict
from typing import Any, Optional


class MemoryCache:
    """LRU cache with per-entry TTL expiry and eviction at max_size."""

    def __init__(self, ttl: int, max_size: int):
        self._store: OrderedDict[str, tuple[Any, float]] = OrderedDict()
        self._ttl      = ttl
        self._max      = max_size
        self._lock     = threading.Lock()
        self._hits     = 0
        self._misses   = 0

    # ── Core operations ───────────────────────────────────────────────────────

    def get(self, key: str) -> Optional[Any]:
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                self._misses += 1
                return None
            value, ts = entry
            if time.monotonic() - ts > self._ttl:
                del self._store[key]
                self._misses += 1
                return None
            self._store.move_to_end(key)
            self._hits += 1
            return value

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        with self._lock:
            if key in self._store:
                self._store.move_to_end(key)
            self._store[key] = (value, time.monotonic())
            if len(self._store) > self._max:
                self._store.popitem(last=False)   # evict LRU

    def delete(self, key: str) -> None:
        with self._lock:
            self._store.pop(key, None)

    def invalidate_prefix(self, prefix: str) -> int:
        with self._lock:
            keys = [k for k in self._store if k.startswith(prefix)]
            for k in keys:
                del self._store[k]
            return len(keys)

    def clear(self) -> None:
        with self._lock:
            self._store.clear()

    # ── Observability ─────────────────────────────────────────────────────────

    def stats(self) -> dict:
        with self._lock:
            total = self._hits + self._misses
            return {
                "backend":     "in-memory (DEV/TEST — use Redis in production)",
                "size":        len(self._store),
                "max_size":    self._max,
                "hits":        self._hits,
                "misses":      self._misses,
                "hit_rate":    round(self._hits / total, 3) if total else 0.0,
                "ttl_seconds": self._ttl,
            }
