"""
app/api/tenants.py  —  Tenant management and JWT auth routes.

POST   /api/v1/tenants              Create tenant (admin)
GET    /api/v1/tenants              List all tenants (admin)
GET    /api/v1/tenants/{id}         Tenant details (admin or self)
GET    /api/v1/tenants/{id}/stats   Document stats (admin or self)
DELETE /api/v1/tenants/{id}         Deactivate tenant (admin)
POST   /api/v1/auth/token           Exchange API key → JWT
"""
from flask import Blueprint, request, g

from app.core.auth      import require_auth, require_admin, create_token
from app.core.auth      import tenant_from_api_key
from app.models.tenant  import TenantInput
from app.services       import TenantService
from .responses         import created, ok, not_found, validation_error, error

tenants_bp = Blueprint("tenants", __name__)


# ── Tenant CRUD ───────────────────────────────────────────────────────────────

@tenants_bp.route("/tenants", methods=["POST"])
@require_admin
def create_tenant():
    """Create a new tenant. Returns the record including the API key (shown once)."""
    body = request.get_json(silent=True) or {}
    inp  = TenantInput.from_dict(body)
    errs = inp.validate()
    if errs:
        return validation_error(errs)
    tenant = TenantService.create(inp)
    return created(tenant)


@tenants_bp.route("/tenants", methods=["GET"])
@require_admin
def list_tenants():
    return ok(TenantService.list_all())


@tenants_bp.route("/tenants/<tenant_id>", methods=["GET"])
@require_auth
def get_tenant(tenant_id: str):
    if not g.tenant.get("is_admin") and g.tenant["id"] != tenant_id:
        return error("Forbidden", 403)
    tenant = TenantService.get(tenant_id)
    if tenant is None:
        return not_found("Tenant", tenant_id)
    return ok(tenant)


@tenants_bp.route("/tenants/<tenant_id>/stats", methods=["GET"])
@require_auth
def tenant_stats(tenant_id: str):
    if not g.tenant.get("is_admin") and g.tenant["id"] != tenant_id:
        return error("Forbidden", 403)
    return ok(TenantService.get_stats(tenant_id))


@tenants_bp.route("/tenants/<tenant_id>", methods=["DELETE"])
@require_admin
def deactivate_tenant(tenant_id: str):
    TenantService.deactivate(tenant_id)
    return ok({"message": "Tenant deactivated", "id": tenant_id})


# ── Auth ──────────────────────────────────────────────────────────────────────

@tenants_bp.route("/auth/token", methods=["POST"])
def get_token():
    """Exchange a tenant API key for a short-lived JWT."""
    body    = request.get_json(silent=True) or {}
    api_key = body.get("api_key", "").strip()
    if not api_key:
        return validation_error(["api_key is required"])

    tenant = tenant_from_api_key(api_key)
    if tenant is None:
        return error("Invalid API key", 401)

    return ok({
        "access_token": create_token(tenant["id"]),
        "token_type":   "Bearer",
        "expires_in":   3600 * 24,
        "tenant_id":    tenant["id"],
    })
