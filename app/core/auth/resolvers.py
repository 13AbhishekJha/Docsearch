"""
app/core/auth/resolvers.py  —  Look up tenant from API key or JWT payload.
"""
from app.config import Config
from app.core.db import get_db, fetchone


def tenant_from_api_key(api_key: str) -> dict | None:
    p = "?" if Config.is_sqlite() else "%s"
    f = "1" if Config.is_sqlite() else "TRUE"
    with get_db() as conn:
        return fetchone(conn,
            f"SELECT * FROM tenants WHERE api_key = {p} AND is_active = {f}",
            (api_key,)
        )


def tenant_from_id(tenant_id: str) -> dict | None:
    p = "?" if Config.is_sqlite() else "%s"
    f = "1" if Config.is_sqlite() else "TRUE"
    with get_db() as conn:
        return fetchone(conn,
            f"SELECT * FROM tenants WHERE id = {p} AND is_active = {f}",
            (tenant_id,)
        )
