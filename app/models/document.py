"""
app/models/document.py  —  Document data model and validation helpers.
"""
from dataclasses import dataclass, field
from typing import List, Optional


@dataclass
class DocumentInput:
    """Validated input for indexing a document."""
    title:      str
    content:    str
    author:     str            = ""
    tags:       List[str]      = field(default_factory=list)
    source_url: str            = ""
    doc_type:   str            = "article"
    language:   str            = "en"
    metadata:   dict           = field(default_factory=dict)
    id:         Optional[str]  = None   # caller-supplied stable ID (upsert)

    @classmethod
    def from_dict(cls, data: dict) -> "DocumentInput":
        return cls(
            title      = data.get("title",      "").strip(),
            content    = data.get("content",    "").strip(),
            author     = data.get("author",     ""),
            tags       = data.get("tags",       []),
            source_url = data.get("source_url", ""),
            doc_type   = data.get("doc_type",   "article"),
            language   = data.get("language",   "en"),
            metadata   = data.get("metadata",   {}),
            id         = data.get("id"),
        )

    def validate(self) -> List[str]:
        """Return a list of validation error strings (empty = valid)."""
        errors = []
        if not self.title:
            errors.append("title is required and cannot be blank")
        if not self.content:
            errors.append("content is required and cannot be blank")
        if not isinstance(self.tags, list):
            errors.append("tags must be a list")
        return errors


@dataclass
class SearchParams:
    """Validated parameters for a search request."""
    query:     str
    tenant_id: str
    page:      int            = 1
    size:      int            = 10
    doc_type:  Optional[str] = None
    author:    Optional[str] = None
    tags:      Optional[List[str]] = None
    fuzzy:     bool           = True
    highlight: bool           = True

    @classmethod
    def from_request_args(cls, args: dict, tenant_id: str,
                          max_size: int = 100) -> "SearchParams":
        tags_raw = args.get("tags", "")
        tags = [t.strip() for t in tags_raw.split(",") if t.strip()] or None
        return cls(
            query     = args.get("q", "").strip(),
            tenant_id = tenant_id,
            page      = max(1, int(args.get("page", 1))),
            size      = min(max_size, max(1, int(args.get("size", 10)))),
            doc_type  = args.get("doc_type") or None,
            author    = args.get("author")   or None,
            tags      = tags,
            fuzzy     = args.get("fuzzy",     "true").lower() != "false",
            highlight = args.get("highlight", "true").lower() != "false",
        )
