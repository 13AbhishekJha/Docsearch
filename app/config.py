"""
app/config.py  —  All settings loaded from environment variables.

Database backends (set via DATABASE_URL):
  postgresql://user:pass@postgres:5432/docsearch   ← PRODUCTION (Docker default)
  mysql+pymysql://user:pass@mysql:3306/docsearch   ← MySQL alternative
  sqlite:///docsearch.db                           ← TESTS / local dev ONLY

Cache backends (set via REDIS_URL):
  redis://:pass@redis:6379/0   ← PRODUCTION (Docker default)
  (empty)                      ← falls back to in-process TTL dict (tests/dev)
"""
import os
import secrets


class Config:

    # ── Application ───────────────────────────────────────────────────────────
    APP_NAME   = "DocSearch"
    VERSION    = "1.0.0"
    DEBUG      = os.getenv("DEBUG", "false").lower() == "true"
    SECRET_KEY = os.getenv("SECRET_KEY", secrets.token_hex(32))

    # ── Database ──────────────────────────────────────────────────────────────
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///docsearch.db")

    # ── Redis ─────────────────────────────────────────────────────────────────
    REDIS_URL = os.getenv("REDIS_URL", "")

    # ── Cache ─────────────────────────────────────────────────────────────────
    CACHE_TTL_SECONDS = int(os.getenv("CACHE_TTL_SECONDS", "300"))
    CACHE_MAX_SIZE    = int(os.getenv("CACHE_MAX_SIZE", "10000"))

    # ── Rate limiting ─────────────────────────────────────────────────────────
    RATE_LIMIT_SEARCH     = int(os.getenv("RATE_LIMIT_SEARCH", "100"))   # req/min per tenant
    RATE_LIMIT_INGEST     = int(os.getenv("RATE_LIMIT_INGEST", "50"))    # req/min per tenant
    RATE_LIMIT_WINDOW_SEC = 60

    # ── Pagination ────────────────────────────────────────────────────────────
    DEFAULT_PAGE_SIZE = 10
    MAX_PAGE_SIZE     = 100

    # ── Search ────────────────────────────────────────────────────────────────
    SNIPPET_MAX_TOKENS = 50
    FUZZY_ENABLED      = os.getenv("FUZZY_ENABLED", "true").lower() == "true"

    # ── Auth ──────────────────────────────────────────────────────────────────
    JWT_ALGORITHM    = "HS256"
    JWT_EXPIRY_HOURS = int(os.getenv("JWT_EXPIRY_HOURS", "24"))
    MASTER_API_KEY   = os.getenv("MASTER_API_KEY", "master-key-change-in-prod")

    # ── Async indexing ────────────────────────────────────────────────────────
    ASYNC_INDEXING = os.getenv("ASYNC_INDEXING", "false").lower() == "true"
    QUEUE_MAX_SIZE = 10_000

    # ── Helpers ───────────────────────────────────────────────────────────────
    @classmethod
    def is_sqlite(cls)   -> bool: return cls.DATABASE_URL.startswith("sqlite")
    @classmethod
    def is_postgres(cls) -> bool: return "postgresql" in cls.DATABASE_URL or "postgres" in cls.DATABASE_URL
    @classmethod
    def is_mysql(cls)    -> bool: return "mysql" in cls.DATABASE_URL
    @classmethod
    def use_redis(cls)   -> bool: return bool(cls.REDIS_URL)
