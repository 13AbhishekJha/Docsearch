"""
app/api/search.py  —  Full-text search route.

GET /api/v1/search
  ?q          required   search query
  &page       default 1
  &size       default 10, max 100
  &doc_type              exact filter
  &author                partial-match filter
  &tags                  comma-separated tag filter
  &fuzzy      default true
  &highlight  default true
"""
from flask import Blueprint, request, g

from app.core.auth       import require_auth
from app.models.document import SearchParams
from app.services        import SearchEngine
from .responses          import ok, error
from .rate_guard         import check as rate_check

search_bp = Blueprint("search", __name__)


@search_bp.route("/search", methods=["GET"])
@require_auth
def search():
    """Full-text search with BM25 ranking, fuzzy matching, facets, and highlights."""
    limit = rate_check("search")
    if limit:
        return limit

    params = SearchParams.from_request_args(request.args, g.tenant["id"])

    if not params.query:
        return error("Query parameter 'q' is required", 400)

    # Admin may override tenant scope via ?tenant=<id>
    override = request.args.get("tenant")
    if override and g.tenant.get("is_admin"):
        params.tenant_id = override

    result = SearchEngine.search(params)
    return ok(result)
