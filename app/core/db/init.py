"""
app/core/db/init.py  —  Database initialisation entry point.

  PostgreSQL  →  schema already applied by Docker init SQL
                 (scripts/init_postgres.sql); this just validates the connection.
  MySQL       →  same pattern as PostgreSQL.
  SQLite      →  creates tables inline; used for tests / local dev ONLY.
"""
from app.config import Config
from app.core.db.connection import get_db
from app.core.db.helpers import execute


def init_db() -> None:
    if Config.is_sqlite():
        _init_sqlite()
    else:
        _verify_postgres_or_mysql()


def _init_sqlite() -> None:
    from app.core.db.schema_sqlite import create_tables
    with get_db() as conn:
        create_tables(conn)
    print(f"[DB] SQLite initialised (TESTS/DEV only) → {Config.DATABASE_URL}")
    print("[DB] ⚠  Switch DATABASE_URL to postgresql:// for any real deployment.")


def _verify_postgres_or_mysql() -> None:
    driver = "PostgreSQL" if Config.is_postgres() else "MySQL"
    try:
        with get_db() as conn:
            execute(conn, "SELECT 1").fetchone()
        print(f"[DB] {driver} connection verified ✓")
    except Exception as exc:
        raise RuntimeError(f"[DB] {driver} connection failed: {exc}") from exc
