"""
app/services/search/postgres_search.py  —  PostgreSQL FTS (PRODUCTION).

Features:
  websearch_to_tsquery()  natural-language query parsing (PG ≥ 11)
  ts_rank_cd()            BM25-style relevance ranking with doc-length norm
  ts_headline()           native highlighted snippet generation
  pg_trgm  %  operator   trigram similarity for fuzzy/typo tolerance
  GIN index               O(log n) lookup on pre-computed tsvector column
"""
from app.core.db import get_db, fetchone, fetchall
from app.models.document import SearchParams

from .facets import build_facets
from ..document.normaliser import normalise


def search_postgres(params: SearchParams) -> dict:
    # ── Base filters (always applied) ─────────────────────────────────────────
    filters = ["d.tenant_id = %s", "d.is_deleted = FALSE"]
    f_args  = [params.tenant_id]

    if params.doc_type:
        filters.append("d.doc_type = %s")
        f_args.append(params.doc_type)
    if params.author:
        filters.append("d.author ILIKE %s")
        f_args.append(f"%{params.author}%")
    if params.tags:
        for tag in params.tags:
            filters.append("%s = ANY(d.tags)")
            f_args.append(tag)

    where = " AND ".join(filters)

    # ── FTS clause: exact + optional trigram fuzzy ────────────────────────────
    if params.fuzzy:
        fts_clause = (
            "(d.search_vector @@ websearch_to_tsquery('english', %s)"
            " OR d.title %% %s)"
        )
        fts_args = [params.query, params.query]
    else:
        fts_clause = "d.search_vector @@ websearch_to_tsquery('english', %s)"
        fts_args   = [params.query]

    # ── Ranking expression ────────────────────────────────────────────────────
    rank_sql  = "ts_rank_cd(d.search_vector, websearch_to_tsquery('english', %s), 32) AS _score"
    rank_args = [params.query]

    # ── Snippet / highlight ───────────────────────────────────────────────────
    if params.highlight:
        snip_sql  = (
            ", ts_headline('english', d.content,"
            " websearch_to_tsquery('english', %s),"
            " 'MaxFragments=2,MaxWords=30,MinWords=10,"
            "StartSel=<mark>,StopSel=</mark>') AS _snippet"
        )
        snip_args = [params.query]
    else:
        snip_sql  = ", NULL AS _snippet"
        snip_args = []

    full_where = f"({fts_clause}) AND {where}"
    offset     = (params.page - 1) * params.size

    with get_db() as conn:
        rows = fetchall(conn, f"""
            SELECT d.*, {rank_sql} {snip_sql}
            FROM documents d
            WHERE {full_where}
            ORDER BY _score DESC
            LIMIT %s OFFSET %s
        """, rank_args + fts_args + f_args + snip_args + [params.size, offset])

        cnt_row = fetchone(conn, f"""
            SELECT COUNT(*) AS c
            FROM documents d
            WHERE {full_where}
        """, fts_args + f_args)

        facet_rows = fetchall(conn, f"""
            SELECT d.doc_type, d.author, COUNT(*) AS cnt
            FROM documents d
            WHERE ({fts_clause})
              AND d.tenant_id = %s AND d.is_deleted = FALSE
            GROUP BY d.doc_type, d.author
        """, fts_args + [params.tenant_id])

    hits = []
    for row in rows:
        doc = normalise(row)
        doc["_score"]   = round(float(doc.pop("_score",   0) or 0), 6)
        doc["_snippet"] = doc.pop("_snippet", "") or ""
        hits.append(doc)

    return {
        "total":  (cnt_row or {}).get("c", 0),
        "page":   params.page,
        "size":   params.size,
        "hits":   hits,
        "facets": build_facets(facet_rows),
    }
