"""
app/core/ratelimit/__init__.py  —  Auto-selects Redis or in-memory limiter.
"""
from app.config import Config


def _build():
    if Config.use_redis():
        try:
            from .redis_limiter import RedisRateLimiter
            return RedisRateLimiter(Config.REDIS_URL)
        except Exception as exc:
            print(f"[RateLimit] Redis unavailable ({exc}), using in-memory limiter")
    from .memory import MemoryRateLimiter
    return MemoryRateLimiter()


rate_limiter = _build()
