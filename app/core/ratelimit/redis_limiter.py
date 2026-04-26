"""
app/core/ratelimit/redis_limiter.py  —  Redis-backed distributed rate limiter.

Uses atomic INCR + EXPIREAT — safe across multiple API replicas.

Production note: for sub-millisecond limiting at 10k+ RPS, replace with
a Lua script or the redis-cell (token-bucket) module.
"""
import time
from typing import Tuple

from app.config import Config


class RedisRateLimiter:

    def __init__(self, redis_url: str):
        import redis
        self._r = redis.from_url(redis_url, decode_responses=True)
        self._r.ping()
        print("[RateLimit] Redis rate limiter connected ✓")

    def check(self, tenant_id: str, operation: str) -> Tuple[bool, int, int]:
        limit  = self._limit(operation)
        window = Config.RATE_LIMIT_WINDOW_SEC
        key    = f"rl:{tenant_id}:{operation}"
        now    = int(time.time())
        reset_at = (now // window + 1) * window

        pipe  = self._r.pipeline()
        pipe.incr(key)
        pipe.expireat(key, reset_at)
        count = pipe.execute()[0]

        remaining = max(0, limit - count)
        return count <= limit, remaining, reset_at

    @staticmethod
    def _limit(operation: str) -> int:
        return Config.RATE_LIMIT_SEARCH if operation == "search" else Config.RATE_LIMIT_INGEST
