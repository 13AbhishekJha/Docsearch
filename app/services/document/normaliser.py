"""
app/services/document/normaliser.py  —  Convert raw DB rows to clean dicts.

PostgreSQL returns tags as a native Python list and metadata as a dict
(via psycopg2 JSONB auto-parse).  SQLite and MySQL store both as JSON
strings that need decoding.  This module unifies both cases.
"""
import json
from typing import Optional


def normalise(row: Optional[dict]) -> Optional[dict]:
    """
    Decode JSON-encoded fields and cast backend-specific types.
    Returns None if row is None.
    """
    if row is None:
        return None

    row = dict(row)

    # tags: PG → native list | SQLite/MySQL → '["a","b"]'
    tags = row.get("tags", [])
    if isinstance(tags, str):
        try:
            row["tags"] = json.loads(tags)
        except (ValueError, TypeError):
            row["tags"] = []

    # metadata: PG/psycopg2 may auto-parse JSONB; SQLite stores as string
    meta = row.get("metadata", {})
    if isinstance(meta, str):
        try:
            row["metadata"] = json.loads(meta)
        except (ValueError, TypeError):
            row["metadata"] = {}

    # is_deleted: SQLite stores 0/1 integers
    if "is_deleted" in row:
        row["is_deleted"] = bool(row["is_deleted"])

    # is_active: same SQLite 0/1 pattern (tenants table)
    if "is_active" in row:
        row["is_active"] = bool(row["is_active"])

    return row


def normalise_many(rows: list[dict]) -> list[dict]:
    return [normalise(r) for r in rows]
