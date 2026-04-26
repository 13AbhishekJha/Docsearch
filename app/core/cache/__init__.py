"""
app/core/cache/__init__.py  —  Cache singleton, auto-selects Redis or in-memory.

  REDIS_URL set   →  Redis 7 (shared across all workers)
  REDIS_URL empty →  MemoryCache (per-process, tests / local dev)
"""
from app.config import Config
from .keys import search_key, doc_key, tenant_prefix


def _build():
    if Config.use_redis():
        try:
            from .redis_backend import RedisCache
            return RedisCache(Config.REDIS_URL, Config.CACHE_TTL_SECONDS)
        except Exception as exc:
            print(f"[Cache] Redis unavailable ({exc}), falling back to in-memory")
    print("[Cache] Using in-memory cache (dev/test)")
    from .memory import MemoryCache
    return MemoryCache(Config.CACHE_TTL_SECONDS, Config.CACHE_MAX_SIZE)


cache = _build()

__all__ = ["cache", "search_key", "doc_key", "tenant_prefix"]
