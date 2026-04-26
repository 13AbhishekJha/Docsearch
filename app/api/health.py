"""
app/api/health.py  —  Liveness, readiness, and metrics endpoints.

GET /health         Liveness probe  (is the process alive?)
GET /health/ready   Readiness probe (are DB + cache reachable?)
GET /metrics        Operational metrics for monitoring
"""
import time

from flask import Blueprint

from app.config    import Config
from app.core.db   import get_db, execute
from app.core.cache import cache
from .responses    import ok, error

health_bp   = Blueprint("health", __name__)
_start_time = time.time()


# ── Dependency checks ─────────────────────────────────────────────────────────

def _check_db() -> dict:
    try:
        with get_db() as conn:
            execute(conn, "SELECT 1").fetchone()
        backend = (
            "postgresql" if Config.is_postgres() else
            "mysql"      if Config.is_mysql()    else
            "sqlite (DEV/TEST — use PostgreSQL in production)"
        )
        return {"status": "ok", "backend": backend}
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


def _check_cache() -> dict:
    try:
        cache.set("__ping__", "pong", ttl=5)
        val     = cache.get("__ping__")
        backend = "redis" if Config.use_redis() else "in-memory (DEV/TEST)"
        return {"status": "ok" if val == "pong" else "degraded",
                "backend": backend}
    except Exception as exc:
        return {"status": "error", "error": str(exc)}


# ── Routes ────────────────────────────────────────────────────────────────────

@health_bp.route("/health", methods=["GET"])
def liveness():
    """Always returns 200 if the process is alive."""
    return ok({
        "status":        "ok",
        "service":       Config.APP_NAME,
        "version":       Config.VERSION,
        "uptime_sec":    round(time.time() - _start_time, 1),
        "db_backend":    "postgresql" if Config.is_postgres() else
                         "mysql"      if Config.is_mysql()    else "sqlite",
        "cache_backend": "redis" if Config.use_redis() else "in-memory",
    })


@health_bp.route("/health/ready", methods=["GET"])
def readiness():
    """Returns 200 when all dependencies are reachable, 503 otherwise."""
    db    = _check_db()
    cache_check = _check_cache()
    all_ok = all(c["status"] == "ok" for c in [db, cache_check])
    payload = {
        "status":     "ok" if all_ok else "degraded",
        "checks":     {"database": db, "cache": cache_check},
        "uptime_sec": round(time.time() - _start_time, 1),
    }
    return ok(payload) if all_ok else (payload, 503)


@health_bp.route("/metrics", methods=["GET"])
def metrics():
    """Operational metrics: document counts, cache stats, runtime config."""
    try:
        with get_db() as conn:
            ff  = "0" if Config.is_sqlite() else "FALSE"
            tf  = "1" if Config.is_sqlite() else "TRUE"
            docs   = execute(conn, f"SELECT COUNT(*) AS c FROM documents WHERE is_deleted = {ff}").fetchone()
            tenants = execute(conn, f"SELECT COUNT(*) AS c FROM tenants WHERE is_active = {tf}").fetchone()
        doc_count    = (dict(docs)    or {}).get("c", 0)
        tenant_count = (dict(tenants) or {}).get("c", 0)
    except Exception:
        doc_count = tenant_count = -1

    return ok({
        "service":        Config.APP_NAME,
        "version":        Config.VERSION,
        "uptime_sec":     round(time.time() - _start_time, 1),
        "documents":      doc_count,
        "active_tenants": tenant_count,
        "cache":          cache.stats(),
        "config": {
            "db_backend":        "postgresql" if Config.is_postgres() else
                                 "mysql"      if Config.is_mysql()    else
                                 "sqlite (DEV/TEST ONLY)",
            "cache_backend":     "redis" if Config.use_redis() else "in-memory",
            "async_indexing":    Config.ASYNC_INDEXING,
            "rate_limit_search": Config.RATE_LIMIT_SEARCH,
            "rate_limit_ingest": Config.RATE_LIMIT_INGEST,
        },
    })
