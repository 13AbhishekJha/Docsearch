"""
tests/unit/test_models.py  —  Unit tests for data models and validation.
No DB or Flask context required.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))
os.environ.setdefault("DATABASE_URL", "sqlite:///:memory:")
os.environ.setdefault("REDIS_URL",    "")

from app.models.document import DocumentInput, SearchParams
from app.models.tenant   import TenantInput


class TestDocumentInput:

    def test_valid_document(self):
        inp = DocumentInput.from_dict({"title": "Test", "content": "Body"})
        assert inp.validate() == []

    def test_missing_title(self):
        inp = DocumentInput.from_dict({"content": "Body"})
        errs = inp.validate()
        assert any("title" in e for e in errs)

    def test_missing_content(self):
        inp = DocumentInput.from_dict({"title": "T"})
        errs = inp.validate()
        assert any("content" in e for e in errs)

    def test_blank_title(self):
        inp = DocumentInput.from_dict({"title": "   ", "content": "Body"})
        errs = inp.validate()
        assert any("title" in e for e in errs)

    def test_defaults(self):
        inp = DocumentInput.from_dict({"title": "T", "content": "C"})
        assert inp.doc_type  == "article"
        assert inp.language  == "en"
        assert inp.tags      == []
        assert inp.metadata  == {}
        assert inp.id is None

    def test_stable_id_preserved(self):
        inp = DocumentInput.from_dict({"title": "T", "content": "C", "id": "abc-123"})
        assert inp.id == "abc-123"


class TestSearchParams:

    def test_defaults(self):
        p = SearchParams.from_request_args({"q": "test"}, "t1")
        assert p.query    == "test"
        assert p.page     == 1
        assert p.size     == 10
        assert p.fuzzy    is True
        assert p.highlight is True

    def test_size_capped_at_max(self):
        p = SearchParams.from_request_args({"q": "x", "size": "999"}, "t1")
        assert p.size == 100

    def test_tags_parsed_from_csv(self):
        p = SearchParams.from_request_args({"q": "x", "tags": "python,docker"}, "t1")
        assert p.tags == ["python", "docker"]

    def test_empty_tags_returns_none(self):
        p = SearchParams.from_request_args({"q": "x", "tags": ""}, "t1")
        assert p.tags is None

    def test_fuzzy_disabled(self):
        p = SearchParams.from_request_args({"q": "x", "fuzzy": "false"}, "t1")
        assert p.fuzzy is False


class TestTenantInput:

    def test_valid_tenant(self):
        inp = TenantInput.from_dict({"name": "Acme"})
        assert inp.validate() == []

    def test_empty_name(self):
        inp = TenantInput.from_dict({"name": ""})
        assert len(inp.validate()) > 0

    def test_missing_name(self):
        inp = TenantInput.from_dict({})
        assert len(inp.validate()) > 0
