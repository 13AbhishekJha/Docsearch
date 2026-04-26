"""
app/services/document/writer.py  —  Low-level document write operations.

Handles INSERT/UPSERT and soft-DELETE for all three DB backends.
Called directly (sync path) or via the indexing queue (async path).
"""
import json

from app.config import Config
from app.core.db import get_db, execute, ph, bool_false
from app.core.db.utils import now_iso


def insert_document(doc: dict, tenant_id: str) -> None:
    """
    Upsert a document row.  Backend-aware SQL:
      SQLite     →  INSERT OR REPLACE
      PostgreSQL →  INSERT … ON CONFLICT DO UPDATE  (tags as native TEXT[])
      MySQL      →  INSERT … ON DUPLICATE KEY UPDATE (tags as JSON string)
    """
    with get_db() as conn:
        if Config.is_sqlite():
            _insert_sqlite(conn, doc, tenant_id)
        elif Config.is_postgres():
            _insert_postgres(conn, doc, tenant_id)
        else:
            _insert_mysql(conn, doc, tenant_id)


def soft_delete_document(doc_id: str, tenant_id: str) -> None:
    """Mark a document as deleted without removing the row."""
    p  = ph()
    tf = "1" if Config.is_sqlite() else "TRUE"
    with get_db() as conn:
        execute(conn,
            f"UPDATE documents SET is_deleted = {tf}, updated_at = {p} "
            f"WHERE id = {p} AND tenant_id = {p}",
            (now_iso(), doc_id, tenant_id)
        )


# ── Backend-specific INSERT helpers ──────────────────────────────────────────

def _common_values(doc: dict, tenant_id: str) -> tuple:
    return (
        doc["id"], tenant_id,
        doc["title"], doc["content"],
        doc.get("author", ""),
        doc.get("source_url", ""),
        doc.get("doc_type", "article"),
        doc.get("language", "en"),
        doc["created_at"], doc["updated_at"],
    )


def _insert_sqlite(conn, doc: dict, tenant_id: str) -> None:
    tags     = json.dumps(doc.get("tags", []))
    metadata = json.dumps(doc.get("metadata", {}))
    vals     = _common_values(doc, tenant_id)
    execute(conn, """
        INSERT OR REPLACE INTO documents
            (id, tenant_id, title, content, author, source_url, doc_type, language,
             created_at, updated_at, tags, metadata)
        VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
    """, vals + (tags, metadata))


def _insert_postgres(conn, doc: dict, tenant_id: str) -> None:
    tags     = doc.get("tags", [])          # native TEXT[] — no JSON encoding
    metadata = json.dumps(doc.get("metadata", {}))
    vals     = _common_values(doc, tenant_id)
    execute(conn, """
        INSERT INTO documents
            (id, tenant_id, title, content, author, source_url, doc_type, language,
             created_at, updated_at, tags, metadata)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON CONFLICT (id, tenant_id) DO UPDATE SET
            title      = EXCLUDED.title,
            content    = EXCLUDED.content,
            author     = EXCLUDED.author,
            tags       = EXCLUDED.tags,
            source_url = EXCLUDED.source_url,
            doc_type   = EXCLUDED.doc_type,
            metadata   = EXCLUDED.metadata,
            updated_at = EXCLUDED.updated_at,
            is_deleted = FALSE
    """, vals + (tags, metadata))


def _insert_mysql(conn, doc: dict, tenant_id: str) -> None:
    tags     = json.dumps(doc.get("tags", []))
    metadata = json.dumps(doc.get("metadata", {}))
    vals     = _common_values(doc, tenant_id)
    execute(conn, """
        INSERT INTO documents
            (id, tenant_id, title, content, author, source_url, doc_type, language,
             created_at, updated_at, tags, metadata)
        VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
        ON DUPLICATE KEY UPDATE
            title      = VALUES(title),
            content    = VALUES(content),
            author     = VALUES(author),
            tags       = VALUES(tags),
            updated_at = VALUES(updated_at)
    """, vals + (tags, metadata))
