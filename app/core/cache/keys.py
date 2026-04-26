"""
app/core/cache/keys.py  —  Cache key construction helpers.

All keys include tenant_id to prevent cross-tenant cache collisions.
"""
import hashlib
import json
from typing import Optional


def search_key(tenant_id: str, query: str, page: int, size: int,
               doc_type: Optional[str], author: Optional[str]) -> str:
    """
    Deterministic key for a search result page.
    SHA-256 of the query parameters → 16-char hex suffix.
    """
    raw = json.dumps(
        {"t": tenant_id, "q": query, "p": page,
         "s": size, "dt": doc_type, "a": author},
        sort_keys=True
    )
    digest = hashlib.sha256(raw.encode()).hexdigest()[:16]
    return f"search:{tenant_id}:{digest}"


def doc_key(tenant_id: str, doc_id: str) -> str:
    return f"doc:{tenant_id}:{doc_id}"


def tenant_prefix(tenant_id: str) -> str:
    """Prefix covering all cache entries for a tenant (for bulk invalidation)."""
    return f"search:{tenant_id}:"
