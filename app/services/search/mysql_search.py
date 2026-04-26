"""
app/services/search/mysql_search.py  —  MySQL 8 FTS (alternative production).

Features:
  MATCH … AGAINST (IN BOOLEAN MODE)  InnoDB FULLTEXT index
  Python-side highlight               MySQL lacks ts_headline equivalent

To use MySQL instead of PostgreSQL:
  1. Set DATABASE_URL=mysql+pymysql://user:pass@mysql:3306/docsearch in .env
  2. Swap the postgres service for mysql:8 in docker-compose.yml
  3. No code changes required — engine.py dispatches here automatically.
"""
from app.core.db import get_db, fetchone, fetchall
from app.models.document import SearchParams

from .query_builder import build_mysql_bool_query
from .highlighter   import highlight
from .facets        import build_facets
from ..document.normaliser import normalise


def search_mysql(params: SearchParams) -> dict:
    bool_query = build_mysql_bool_query(params.query)

    # ── Base filters ──────────────────────────────────────────────────────────
    filters = ["d.tenant_id = %s", "d.is_deleted = 0"]
    f_args  = [params.tenant_id]

    if params.doc_type:
        filters.append("d.doc_type = %s")
        f_args.append(params.doc_type)
    if params.author:
        filters.append("d.author LIKE %s")
        f_args.append(f"%{params.author}%")

    where  = " AND ".join(filters)
    offset = (params.page - 1) * params.size

    fts_match = "MATCH(d.title, d.content, d.author) AGAINST (%s IN BOOLEAN MODE)"

    with get_db() as conn:
        rows = fetchall(conn, f"""
            SELECT d.*, {fts_match} AS _score
            FROM documents d
            WHERE {fts_match} AND {where}
            ORDER BY _score DESC
            LIMIT %s OFFSET %s
        """, [bool_query, bool_query] + f_args + [params.size, offset])

        cnt_row = fetchone(conn, f"""
            SELECT COUNT(*) AS c
            FROM documents d
            WHERE {fts_match} AND {where}
        """, [bool_query] + f_args)

        facet_rows = fetchall(conn, f"""
            SELECT d.doc_type, d.author, COUNT(*) AS cnt
            FROM documents d
            WHERE {fts_match}
              AND d.tenant_id = %s AND d.is_deleted = 0
            GROUP BY d.doc_type, d.author
        """, [bool_query, params.tenant_id])

    hits = []
    for row in rows:
        doc = normalise(row)
        doc["_score"]   = round(float(doc.pop("_score",   0) or 0), 6)
        doc["_snippet"] = (
            highlight(doc.get("content", ""), params.query)
            if params.highlight else ""
        )
        hits.append(doc)

    return {
        "total":  (cnt_row or {}).get("c", 0),
        "page":   params.page,
        "size":   params.size,
        "hits":   hits,
        "facets": build_facets(facet_rows),
    }
