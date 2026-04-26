"""
app/services/search/highlighter.py  —  Python-side keyword highlighter.

Used as a fallback when the DB backend does not provide a native
highlight function (MySQL lacks ts_headline; SQLite uses snippet()).

Wraps matched terms with <mark>…</mark> and returns a short fragment.
"""
import re


def highlight(content: str, query: str,
              fragment_size: int = 400, max_marks: int = 5) -> str:
    """
    Return a highlighted fragment of `content` for the given `query`.

    Strips FTS syntax characters from query tokens before matching.
    Returns up to `fragment_size` characters.
    """
    if not content or not query:
        return content[:fragment_size] if content else ""

    # Clean query tokens: remove FTS metacharacters (" * : + -)
    words = [
        w.strip('"*:+-')
        for w in query.split()
        if len(w.strip('"*:+-')) > 2
    ]

    # Work on a limited slice to avoid huge allocations
    fragment = content[:fragment_size * 3]

    for word in words:
        pattern = rf'(?i)({re.escape(word)})'
        fragment = re.sub(pattern, r'<mark>\1</mark>',
                          fragment, count=max_marks)

    return fragment[:fragment_size * 2]
