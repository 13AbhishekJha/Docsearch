"""
app/core/auth/decorators.py  —  Flask route decorators for auth.

@require_auth  — resolves tenant from X-API-Key or Bearer JWT; sets g.tenant
@require_admin — requires the master API key
"""
import jwt
from functools import wraps
from flask import request, g, jsonify

from app.config import Config
from .tokens    import decode_token
from .resolvers import tenant_from_api_key, tenant_from_id

_ADMIN_TENANT = {"id": "__admin__", "name": "Admin", "is_admin": True}


def require_auth(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        tenant = _resolve_tenant()
        if tenant is None:
            return jsonify({"error": "Unauthorised — provide X-API-Key or Bearer token"}), 401
        g.tenant = tenant
        return f(*args, **kwargs)
    return decorated


def require_admin(f):
    @wraps(f)
    def decorated(*args, **kwargs):
        if request.headers.get("X-API-Key") != Config.MASTER_API_KEY:
            return jsonify({"error": "Admin access required"}), 403
        g.tenant = _ADMIN_TENANT
        return f(*args, **kwargs)
    return decorated


# ── Internal ──────────────────────────────────────────────────────────────────

def _resolve_tenant() -> dict | None:
    api_key = request.headers.get("X-API-Key", "")
    if api_key:
        if api_key == Config.MASTER_API_KEY:
            return _ADMIN_TENANT
        return tenant_from_api_key(api_key)

    auth = request.headers.get("Authorization", "")
    if auth.startswith("Bearer "):
        try:
            payload = decode_token(auth[7:])
            return tenant_from_id(payload["sub"])
        except jwt.ExpiredSignatureError:
            return None
        except jwt.InvalidTokenError:
            return None

    return None
