"""
app/core/ratelimit/memory.py  —  In-process fixed-window rate limiter.

Not shared between Gunicorn workers; use RedisRateLimiter in production.
"""
import time
import threading
from collections import defaultdict
from typing import Tuple

from app.config import Config


class MemoryRateLimiter:

    def __init__(self):
        self._windows: dict[str, tuple[int, float]] = defaultdict(lambda: (0, 0.0))
        self._lock = threading.Lock()

    def check(self, tenant_id: str, operation: str) -> Tuple[bool, int, int]:
        """
        Returns (allowed, remaining, reset_at_unix).
        Increments the counter before returning — call once per request.
        """
        limit  = self._limit(operation)
        window = Config.RATE_LIMIT_WINDOW_SEC
        key    = f"{tenant_id}:{operation}"
        now    = time.time()

        with self._lock:
            count, win_start = self._windows[key]
            if now - win_start >= window:
                count, win_start = 0, now
            count += 1
            self._windows[key] = (count, win_start)

        reset_at  = int(win_start + window)
        remaining = max(0, limit - count)
        return count <= limit, remaining, reset_at

    @staticmethod
    def _limit(operation: str) -> int:
        return Config.RATE_LIMIT_SEARCH if operation == "search" else Config.RATE_LIMIT_INGEST
