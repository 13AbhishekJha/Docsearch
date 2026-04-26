"""
app/api/rate_guard.py  —  Rate-limit check helper for route handlers.

Returns a 429 response tuple if the tenant is over limit, else None.
"""
from flask import g

from app.core import ratelimit as _rl_mod
from .responses import rate_limited


def check(operation: str):
    """
    Call at the start of any rate-limited endpoint.
    Returns a Flask response (429) if over limit, or None to continue.
    """
    tenant_id = g.tenant["id"]
    allowed, _remaining, reset_at = _rl_mod.rate_limiter.check(tenant_id, operation)
    if not allowed:
        return rate_limited(reset_at)
    return None
