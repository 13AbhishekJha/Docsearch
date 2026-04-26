"""
app/core/cache/redis_backend.py  —  Redis 7 cache backend (PRODUCTION).

Key design:
  search:{tenant_id}:{hash}   →  serialised search result page
  doc:{tenant_id}:{doc_id}    →  serialised single document
  rl:{tenant_id}:{op}         →  rate-limit counters (see ratelimit package)

Invalidation strategy: SCAN-based prefix delete on every write.
For very large key spaces (>100k keys/tenant) switch to a Redis Set
per tenant that tracks all keys, then SMEMBERS + DEL in a pipeline.
"""
import json
from typing import Any, Optional


class RedisCache:

    def __init__(self, url: str, ttl: int):
        import redis
        self._r   = redis.from_url(url, decode_responses=True)
        self._ttl = ttl
        self._r.ping()
        print("[Cache] Redis connected ✓")

    # ── Core operations ───────────────────────────────────────────────────────

    def get(self, key: str) -> Optional[Any]:
        try:
            raw = self._r.get(key)
            return json.loads(raw) if raw is not None else None
        except Exception:
            return None

    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        try:
            self._r.setex(key, ttl or self._ttl, json.dumps(value))
        except Exception:
            pass   # cache failures are non-fatal

    def delete(self, key: str) -> None:
        try:
            self._r.delete(key)
        except Exception:
            pass

    def invalidate_prefix(self, prefix: str) -> int:
        try:
            keys = list(self._r.scan_iter(f"{prefix}*", count=500))
            if keys:
                self._r.delete(*keys)
            return len(keys)
        except Exception:
            return 0

    def clear(self) -> None:
        try:
            self._r.flushdb()
        except Exception:
            pass

    # ── Observability ─────────────────────────────────────────────────────────

    def stats(self) -> dict:
        try:
            info = self._r.info("stats")
            return {
                "backend":     "redis",
                "hits":        info.get("keyspace_hits",   0),
                "misses":      info.get("keyspace_misses", 0),
                "ttl_seconds": self._ttl,
            }
        except Exception:
            return {"backend": "redis", "status": "unavailable"}
