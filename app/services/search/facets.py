"""
app/services/search/facets.py  —  Aggregate facet counts from DB result rows.

Facets returned on every search response:
  doc_type  →  { "article": 12, "tutorial": 8, ... }
  author    →  { "Alice Chen": 10, "Bob Roy": 5, ... }
"""


def build_facets(rows: list[dict]) -> dict:
    """
    Aggregate GROUP-BY rows (each with doc_type, author, cnt)
    into the facets response structure.
    """
    type_counts:   dict[str, int] = {}
    author_counts: dict[str, int] = {}

    for row in rows:
        dt  = row.get("doc_type") or "unknown"
        au  = row.get("author")   or "unknown"
        cnt = int(row.get("cnt",  1))
        type_counts[dt]   = type_counts.get(dt, 0)   + cnt
        author_counts[au] = author_counts.get(au, 0) + cnt

    return {
        "doc_type": type_counts,
        "author":   author_counts,
    }
