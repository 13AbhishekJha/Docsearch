"""
app/services/search/sqlite_search.py  —  SQLite FTS5 search (TESTS / dev only).

Uses:
  bm25()    for relevance ranking
  snippet() for highlighted excerpt generation
  FTS5 MATCH for the search predicate

⚠  Not used in production.  Switch DATABASE_URL to postgresql:// for
   any real deployment.
"""
from app.config import Config
from app.core.db import get_db, fetchone, fetchall
from app.models.document import SearchParams

from .query_builder import build_sqlite_fts_query
from .facets        import build_facets
from ..document.normaliser import normalise


def search_sqlite(params: SearchParams) -> dict:
    fts_query = build_sqlite_fts_query(params.query, fuzzy=params.fuzzy)

    # ── Build WHERE filter ────────────────────────────────────────────────────
    filters = ["d.tenant_id = ?", "d.is_deleted = 0"]
    args    = [params.tenant_id]

    if params.doc_type:
        filters.append("d.doc_type = ?")
        args.append(params.doc_type)
    if params.author:
        filters.append("d.author LIKE ?")
        args.append(f"%{params.author}%")
    if params.tags:
        for tag in params.tags:
            filters.append("d.tags LIKE ?")
            args.append(f'%"{tag}"%')

    where  = " AND ".join(filters)
    offset = (params.page - 1) * params.size
    snip   = Config.SNIPPET_MAX_TOKENS

    with get_db() as conn:
        rows = fetchall(conn, f"""
            SELECT d.*,
                bm25(documents_fts) AS _score,
                snippet(documents_fts, 3, '<mark>', '</mark>', '...', {snip}) AS _snippet
            FROM documents_fts
            JOIN documents d
              ON documents_fts.id        = d.id
             AND documents_fts.tenant_id = d.tenant_id
            WHERE documents_fts MATCH ?
              AND {where}
            ORDER BY _score
            LIMIT ? OFFSET ?
        """, [fts_query] + args + [params.size, offset])

        cnt_row = fetchone(conn, f"""
            SELECT COUNT(*) AS c
            FROM documents_fts
            JOIN documents d
              ON documents_fts.id        = d.id
             AND documents_fts.tenant_id = d.tenant_id
            WHERE documents_fts MATCH ?
              AND {where}
        """, [fts_query] + args)

        facet_rows = fetchall(conn, f"""
            SELECT d.doc_type, d.author, COUNT(*) AS cnt
            FROM documents_fts
            JOIN documents d
              ON documents_fts.id        = d.id
             AND documents_fts.tenant_id = d.tenant_id
            WHERE documents_fts MATCH ?
              AND d.tenant_id = ? AND d.is_deleted = 0
            GROUP BY d.doc_type, d.author
        """, [fts_query, params.tenant_id])

    hits = []
    for row in rows:
        doc = normalise(row)
        doc["_score"]   = round(abs(float(doc.pop("_score",   0) or 0)), 4)
        doc["_snippet"] = doc.pop("_snippet", "") or ""
        hits.append(doc)

    return {
        "total":  (cnt_row or {}).get("c", 0),
        "page":   params.page,
        "size":   params.size,
        "hits":   hits,
        "facets": build_facets(facet_rows),
    }
