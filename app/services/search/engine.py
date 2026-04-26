"""
app/services/search/engine.py  —  SearchEngine: cache + backend dispatch.

Sits between the API layer and the backend-specific search functions.
Responsibilities:
  1. Cache lookup (return early on hit)
  2. Dispatch to the correct backend based on DATABASE_URL
  3. Inject timing metadata (took_ms)
  4. Cache store on miss
"""
import time

from app.config import Config
from app.models.document import SearchParams
from app.core.cache import cache, search_key

from .sqlite_search   import search_sqlite
from .postgres_search import search_postgres
from .mysql_search    import search_mysql


class SearchEngine:

    @staticmethod
    def search(params: SearchParams) -> dict:
        """
        Execute a search and return the result dict.
        Cache key is deterministic — identical queries hit the cache.
        """
        ck = search_key(
            params.tenant_id, params.query,
            params.page, params.size,
            params.doc_type, params.author,
        )

        cached = cache.get(ck)
        if cached:
            cached["_from_cache"] = True
            return cached

        t0     = time.perf_counter()
        result = SearchEngine._dispatch(params)
        result["took_ms"]     = round((time.perf_counter() - t0) * 1000, 2)
        result["_from_cache"] = False

        cache.set(ck, result)
        return result

    @staticmethod
    def _dispatch(params: SearchParams) -> dict:
        if Config.is_sqlite():
            return search_sqlite(params)
        if Config.is_postgres():
            return search_postgres(params)
        return search_mysql(params)
