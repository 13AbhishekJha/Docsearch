"""
app/services/tenant/service.py  —  Tenant management operations.

Multi-tenancy model: shared schema, row-level isolation via tenant_id.
Every document query includes WHERE tenant_id = ? — enforced in the
service layer and at the DB level (compound PK, foreign key).
"""
import json
import secrets
from typing import Optional

from app.config import Config
from app.core.db import get_db, execute, fetchone, fetchall, ph, bool_false
from app.core.db.utils import new_id, now_iso
from app.models.tenant import TenantInput


class TenantService:

    @staticmethod
    def create(inp: TenantInput) -> dict:
        """Create a new tenant.  Returns the record including the API key (shown once)."""
        tenant_id = new_id()
        api_key   = f"sk-{secrets.token_urlsafe(32)}"
        ts        = now_iso()
        p         = ph()

        with get_db() as conn:
            execute(conn,
                f"INSERT INTO tenants (id, name, api_key, created_at, metadata) "
                f"VALUES ({p},{p},{p},{p},{p})",
                (tenant_id, inp.name, api_key, ts, json.dumps(inp.metadata))
            )

        return {"id": tenant_id, "name": inp.name,
                "api_key": api_key, "created_at": ts}

    @staticmethod
    def get(tenant_id: str) -> Optional[dict]:
        p = ph()
        with get_db() as conn:
            row = fetchone(conn,
                f"SELECT id, name, created_at, is_active, metadata "
                f"FROM tenants WHERE id = {p}",
                (tenant_id,)
            )
        if row is None:
            return None
        row = dict(row)
        # metadata may be a JSON string (SQLite/MySQL) or dict (PG JSONB)
        meta = row.get("metadata", "{}")
        row["metadata"] = json.loads(meta) if isinstance(meta, str) else meta
        return row

    @staticmethod
    def list_all() -> list[dict]:
        with get_db() as conn:
            rows = fetchall(conn,
                "SELECT id, name, created_at, is_active "
                "FROM tenants ORDER BY created_at DESC"
            )
        return [dict(r) for r in rows]

    @staticmethod
    def deactivate(tenant_id: str) -> None:
        p  = ph()
        ff = "0" if Config.is_sqlite() else "FALSE"
        with get_db() as conn:
            execute(conn,
                f"UPDATE tenants SET is_active = {ff} WHERE id = {p}",
                (tenant_id,)
            )

    @staticmethod
    def get_stats(tenant_id: str) -> dict:
        p  = ph()
        ff = bool_false()

        with get_db() as conn:
            totals = fetchone(conn, f"""
                SELECT
                    COUNT(*) AS total_docs,
                    SUM(CASE WHEN is_deleted = {ff} THEN 1 ELSE 0 END) AS active_docs,
                    SUM(LENGTH(content)) AS total_bytes
                FROM documents WHERE tenant_id = {p}
            """, (tenant_id,))

            by_type = fetchall(conn, f"""
                SELECT doc_type, COUNT(*) AS cnt
                FROM documents
                WHERE tenant_id = {p} AND is_deleted = {ff}
                GROUP BY doc_type
            """, (tenant_id,))

        t = totals or {}
        return {
            "tenant_id":   tenant_id,
            "total_docs":  t.get("total_docs",  0) or 0,
            "active_docs": t.get("active_docs", 0) or 0,
            "total_bytes": t.get("total_bytes", 0) or 0,
            "by_type":     {r["doc_type"]: r["cnt"] for r in by_type},
        }
