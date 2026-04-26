"""
app/core/db/connection.py  —  Connection pool per database backend.

Backend        Driver            How pool works
─────────────────────────────────────────────────
PostgreSQL     psycopg2          ThreadedConnectionPool (min=2, max=20)
MySQL          PyMySQL           per-thread connect (upgrade to pooling in prod)
SQLite         stdlib sqlite3    per-thread connection  (TESTS / dev ONLY)
"""
import sqlite3
import threading
from contextlib import contextmanager

from app.config import Config

_local    = threading.local()   # SQLite per-thread connection
_pg_pool  = None                # psycopg2 ThreadedConnectionPool singleton
_lock     = threading.Lock()    # protects _pg_pool initialisation


# ── SQLite ────────────────────────────────────────────────────────────────────

def _sqlite_conn() -> sqlite3.Connection:
    if not hasattr(_local, "conn") or _local.conn is None:
        path = Config.DATABASE_URL.replace("sqlite:///", "").replace("sqlite://", "") or ":memory:"
        _local.conn = sqlite3.connect(path, check_same_thread=False)
        _local.conn.row_factory = sqlite3.Row
        _local.conn.execute("PRAGMA journal_mode=WAL")
        _local.conn.execute("PRAGMA synchronous=NORMAL")
        _local.conn.execute("PRAGMA foreign_keys=ON")
    return _local.conn


# ── PostgreSQL ────────────────────────────────────────────────────────────────

def _get_pg_pool():
    global _pg_pool
    if _pg_pool is None:
        with _lock:
            if _pg_pool is None:
                from psycopg2 import pool
                _pg_pool = pool.ThreadedConnectionPool(
                    minconn=2, maxconn=20,
                    dsn=Config.DATABASE_URL
                )
    return _pg_pool


# ── Unified context manager ───────────────────────────────────────────────────

@contextmanager
def get_db():
    """
    Yield a DB connection for the configured backend.
    Commits on clean exit; rolls back on exception.
    """
    if Config.is_sqlite():
        conn = _sqlite_conn()
        try:
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
    else:
        pg = _get_pg_pool()
        conn = pg.getconn()
        try:
            import psycopg2.extras
            conn.cursor_factory = psycopg2.extras.RealDictCursor
            yield conn
            conn.commit()
        except Exception:
            conn.rollback()
            raise
        finally:
            pg.putconn(conn)
