"""
app/services/search/query_builder.py  —  Build FTS query strings per backend.

Each function takes the user's raw query string and returns the
backend-specific query expression that goes into the MATCH / @@ clause.
"""
import re


def build_sqlite_fts_query(query: str, fuzzy: bool = True) -> str:
    """
    Convert a user query to an FTS5 MATCH expression.

    Quoted phrases are kept intact: "machine learning"
    Bare words get a trailing * for prefix matching when fuzzy=True.
    Special FTS5 characters are stripped from bare words.

    Examples
    --------
    "docker"              → docker*
    "machine learning"    → machine* learning*
    '"exact phrase"'      → "exact phrase"
    '"exact" docker'      → "exact" docker*
    """
    query = query.strip()
    if not query:
        return '""'

    # Extract quoted phrases
    phrases   = re.findall(r'"[^"]+"', query)
    remainder = re.sub(r'"[^"]+"', '', query).strip()

    tokens = list(phrases)
    for word in remainder.split():
        word = re.sub(r'[^\w\-]', '', word)
        if word:
            tokens.append(f'{word}*' if fuzzy else word)

    return ' '.join(tokens) if tokens else '""'


def build_mysql_bool_query(query: str) -> str:
    """
    Convert a user query to a MySQL BOOLEAN MODE expression.
    Prefix each token with + (required) and append * (prefix match).

    Example:  "docker container" → "+docker* +container*"
    """
    tokens = [f"+{w}*" for w in query.split() if w]
    return ' '.join(tokens) if tokens else query


# PostgreSQL uses websearch_to_tsquery() directly in SQL —
# we pass the raw query string as a parameter, no pre-processing needed.
# This function exists as documentation / future extension point.
def build_pg_query_param(query: str) -> str:
    """Return the query string to pass to websearch_to_tsquery()."""
    return query.strip()
