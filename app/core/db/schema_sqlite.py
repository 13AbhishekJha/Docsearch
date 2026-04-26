"""
app/core/db/schema_sqlite.py  —  SQLite schema (TESTS / local dev ONLY).

⚠  Production uses PostgreSQL. This schema is only applied when
   DATABASE_URL starts with "sqlite".

The FTS5 virtual table mirrors the structure of PostgreSQL's tsvector
closely enough that the same service-layer logic works for both.
"""
from app.core.db.connection import get_db
from app.core.db.helpers import execute


def create_tables(conn) -> None:
    """Create all SQLite tables + FTS5 virtual table + sync triggers."""
    conn.executescript("""
        -- ── Tenants ─────────────────────────────────────────────────────────
        CREATE TABLE IF NOT EXISTS tenants (
            id         TEXT PRIMARY KEY,
            name       TEXT NOT NULL,
            api_key    TEXT NOT NULL UNIQUE,
            created_at TEXT NOT NULL,
            is_active  INTEGER NOT NULL DEFAULT 1,
            metadata   TEXT DEFAULT '{}'
        );

        -- ── Documents ────────────────────────────────────────────────────────
        CREATE TABLE IF NOT EXISTS documents (
            id         TEXT NOT NULL,
            tenant_id  TEXT NOT NULL REFERENCES tenants(id),
            title      TEXT NOT NULL,
            content    TEXT NOT NULL,
            author     TEXT DEFAULT '',
            tags       TEXT DEFAULT '[]',   -- JSON-encoded list
            source_url TEXT DEFAULT '',
            doc_type   TEXT DEFAULT 'article',
            language   TEXT DEFAULT 'en',
            created_at TEXT NOT NULL,
            updated_at TEXT NOT NULL,
            is_deleted INTEGER NOT NULL DEFAULT 0,
            metadata   TEXT DEFAULT '{}',  -- JSON-encoded dict
            PRIMARY KEY (id, tenant_id)
        );

        CREATE INDEX IF NOT EXISTS idx_docs_tenant      ON documents(tenant_id);
        CREATE INDEX IF NOT EXISTS idx_docs_type        ON documents(tenant_id, doc_type);
        CREATE INDEX IF NOT EXISTS idx_docs_created     ON documents(tenant_id, created_at DESC);
        CREATE INDEX IF NOT EXISTS idx_docs_not_deleted ON documents(tenant_id, is_deleted);

        -- ── FTS5 virtual table (TESTS ONLY — PostgreSQL uses tsvector) ───────
        CREATE VIRTUAL TABLE IF NOT EXISTS documents_fts USING fts5(
            id,
            tenant_id   UNINDEXED,
            title,
            content,
            author,
            tags,
            doc_type    UNINDEXED,
            content     = 'documents',
            content_rowid = 'rowid',
            tokenize    = 'unicode61 remove_diacritics 1'
        );

        -- Keep FTS5 in sync via triggers
        CREATE TRIGGER IF NOT EXISTS fts_insert AFTER INSERT ON documents BEGIN
            INSERT INTO documents_fts(rowid, id, tenant_id, title, content, author, tags, doc_type)
            VALUES (new.rowid, new.id, new.tenant_id, new.title, new.content,
                    new.author, new.tags, new.doc_type);
        END;

        CREATE TRIGGER IF NOT EXISTS fts_delete AFTER DELETE ON documents BEGIN
            INSERT INTO documents_fts(documents_fts, rowid, id, tenant_id, title, content, author, tags, doc_type)
            VALUES ('delete', old.rowid, old.id, old.tenant_id, old.title, old.content,
                    old.author, old.tags, old.doc_type);
        END;

        CREATE TRIGGER IF NOT EXISTS fts_update AFTER UPDATE ON documents BEGIN
            INSERT INTO documents_fts(documents_fts, rowid, id, tenant_id, title, content, author, tags, doc_type)
            VALUES ('delete', old.rowid, old.id, old.tenant_id, old.title, old.content,
                    old.author, old.tags, old.doc_type);
            INSERT INTO documents_fts(rowid, id, tenant_id, title, content, author, tags, doc_type)
            VALUES (new.rowid, new.id, new.tenant_id, new.title, new.content,
                    new.author, new.tags, new.doc_type);
        END;

        -- ── Async index queue ────────────────────────────────────────────────
        CREATE TABLE IF NOT EXISTS index_queue (
            id           INTEGER PRIMARY KEY AUTOINCREMENT,
            doc_id       TEXT    NOT NULL,
            tenant_id    TEXT    NOT NULL,
            operation    TEXT    NOT NULL,  -- 'index' | 'delete'
            payload      TEXT,
            status       TEXT    NOT NULL DEFAULT 'pending',
            attempts     INTEGER NOT NULL DEFAULT 0,
            created_at   TEXT    NOT NULL,
            processed_at TEXT
        );
    """)
    conn.commit()
