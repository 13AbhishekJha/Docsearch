"""
app/core/db/helpers.py  —  Unified execute / fetch wrappers.

Abstracts the cursor API differences between sqlite3 and psycopg2
so callers never need to branch on the backend.
"""
from app.config import Config


def execute(conn, sql: str, params=None):
    """Run a query and return the cursor (works for sqlite3 and psycopg2)."""
    if Config.is_sqlite():
        return conn.execute(sql, params or [])
    cur = conn.cursor()
    cur.execute(sql, params or [])
    return cur


def fetchone(conn, sql: str, params=None) -> dict | None:
    """Execute sql and return first row as dict, or None."""
    cur = execute(conn, sql, params)
    row = cur.fetchone()
    return dict(row) if row else None


def fetchall(conn, sql: str, params=None) -> list[dict]:
    """Execute sql and return all rows as list of dicts."""
    cur = execute(conn, sql, params)
    return [dict(r) for r in cur.fetchall()]


# ── Placeholder helper ────────────────────────────────────────────────────────

def ph() -> str:
    """Return the correct parameter placeholder for the active backend."""
    return "?" if Config.is_sqlite() else "%s"


def bool_false() -> str:
    """Return the FALSE literal for the active backend."""
    return "0" if Config.is_sqlite() else "FALSE"


def bool_true() -> str:
    """Return the TRUE literal for the active backend."""
    return "1" if Config.is_sqlite() else "TRUE"
