"""
app/services/document/crud.py  —  Document CRUD operations.

Thin orchestration layer: validates input, calls writer/DB, manages cache.
Search lives in app/services/search/ — this file handles only CRUD.
"""
from typing import Optional

from app.config import Config
from app.models.document import DocumentInput
from app.core.db import get_db, fetchone, fetchall, ph, bool_false
from app.core.db.utils import new_id, now_iso
from app.core.cache import cache, doc_key, tenant_prefix
from app.core.queue import enqueue

from .writer     import insert_document, soft_delete_document
from .normaliser import normalise, normalise_many


class DocumentCRUD:

    # ── Index (create / upsert) ───────────────────────────────────────────────

    @staticmethod
    def index(tenant_id: str, inp: DocumentInput) -> dict:
        """
        Persist a document and return the stored dict.
        If inp.id is supplied the document is upserted (idempotent).
        """
        doc = {
            "id":         inp.id or new_id(),
            "title":      inp.title,
            "content":    inp.content,
            "author":     inp.author,
            "tags":       inp.tags,
            "source_url": inp.source_url,
            "doc_type":   inp.doc_type,
            "language":   inp.language,
            "metadata":   inp.metadata,
            "created_at": now_iso(),
            "updated_at": now_iso(),
        }

        if Config.ASYNC_INDEXING:
            enqueue({"operation": "index", "doc": doc, "tenant_id": tenant_id})
        else:
            insert_document(doc, tenant_id)

        # Invalidate stale search pages and any cached version of this doc
        cache.invalidate_prefix(tenant_prefix(tenant_id))
        cache.delete(doc_key(tenant_id, doc["id"]))

        return {**doc, "tenant_id": tenant_id}

    # ── Get ───────────────────────────────────────────────────────────────────

    @staticmethod
    def get(tenant_id: str, document_id: str) -> Optional[dict]:
        """Fetch a single live document by ID.  Uses cache-aside pattern."""
        ck = doc_key(tenant_id, document_id)
        hit = cache.get(ck)
        if hit:
            return hit

        p  = ph()
        ff = bool_false()
        with get_db() as conn:
            row = fetchone(conn,
                f"SELECT * FROM documents "
                f"WHERE id = {p} AND tenant_id = {p} AND is_deleted = {ff}",
                (document_id, tenant_id)
            )

        if row is None:
            return None

        doc = normalise(row)
        cache.set(ck, doc)
        return doc

    # ── Delete ────────────────────────────────────────────────────────────────

    @staticmethod
    def delete(tenant_id: str, document_id: str) -> bool:
        """Soft-delete a document.  Returns False if it does not exist."""
        if DocumentCRUD.get(tenant_id, document_id) is None:
            return False

        if Config.ASYNC_INDEXING:
            enqueue({"operation": "delete",
                     "doc_id": document_id, "tenant_id": tenant_id})
        else:
            soft_delete_document(document_id, tenant_id)

        cache.delete(doc_key(tenant_id, document_id))
        cache.invalidate_prefix(tenant_prefix(tenant_id))
        return True

    # ── List ──────────────────────────────────────────────────────────────────

    @staticmethod
    def list_all(tenant_id: str, page: int = 1, size: int = 20) -> dict:
        """Paginated list of all live documents for a tenant (no FTS)."""
        size   = min(size, Config.MAX_PAGE_SIZE)
        offset = (page - 1) * size
        p      = ph()
        ff     = bool_false()

        with get_db() as conn:
            rows = fetchall(conn,
                f"SELECT * FROM documents "
                f"WHERE tenant_id = {p} AND is_deleted = {ff} "
                f"ORDER BY created_at DESC LIMIT {p} OFFSET {p}",
                (tenant_id, size, offset)
            )
            cnt = fetchone(conn,
                f"SELECT COUNT(*) AS c FROM documents "
                f"WHERE tenant_id = {p} AND is_deleted = {ff}",
                (tenant_id,)
            )

        return {
            "total": (cnt or {}).get("c", 0),
            "page":  page,
            "size":  size,
            "items": normalise_many(rows),
        }
