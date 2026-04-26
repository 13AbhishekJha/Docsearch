"""
tests/unit/test_normaliser_highlighter.py  —  Unit tests for row normaliser
and Python-side highlighter.  No DB required.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

import json
from app.services.document.normaliser import normalise, normalise_many
from app.services.search.highlighter  import highlight


class TestNormaliser:

    def test_tags_json_string_decoded(self):
        row = {"id": "1", "tags": '["python","docker"]', "metadata": "{}"}
        doc = normalise(row)
        assert doc["tags"] == ["python", "docker"]

    def test_tags_already_list(self):
        row = {"id": "1", "tags": ["python"], "metadata": {}}
        doc = normalise(row)
        assert doc["tags"] == ["python"]

    def test_metadata_json_string_decoded(self):
        row = {"id": "1", "tags": "[]", "metadata": '{"k": "v"}'}
        doc = normalise(row)
        assert doc["metadata"] == {"k": "v"}

    def test_is_deleted_cast_to_bool(self):
        row = {"id": "1", "tags": "[]", "metadata": "{}", "is_deleted": 0}
        doc = normalise(row)
        assert doc["is_deleted"] is False

        row["is_deleted"] = 1
        doc = normalise(row)
        assert doc["is_deleted"] is True

    def test_none_row_returns_none(self):
        assert normalise(None) is None

    def test_normalise_many(self):
        rows = [
            {"id": "1", "tags": '["a"]', "metadata": "{}"},
            {"id": "2", "tags": '["b"]', "metadata": "{}"},
        ]
        docs = normalise_many(rows)
        assert len(docs) == 2
        assert docs[0]["tags"] == ["a"]
        assert docs[1]["tags"] == ["b"]

    def test_broken_json_falls_back_gracefully(self):
        row = {"id": "1", "tags": "NOT_JSON", "metadata": "ALSO_BAD"}
        doc = normalise(row)
        assert doc["tags"]     == []
        assert doc["metadata"] == {}


class TestHighlighter:

    def test_wraps_matching_word(self):
        result = highlight("This is a docker container example.", "docker")
        assert "<mark>docker</mark>" in result

    def test_case_insensitive(self):
        result = highlight("Docker is great.", "docker")
        assert "<mark>" in result

    def test_no_match_returns_fragment(self):
        result = highlight("Nothing to see here.", "xyzzy99")
        assert "<mark>" not in result
        assert len(result) > 0

    def test_empty_content(self):
        assert highlight("", "docker") == ""

    def test_empty_query(self):
        result = highlight("Some content.", "")
        assert result == "Some content."

    def test_strips_fts_metacharacters_from_query(self):
        # query with FTS syntax chars should still produce a match
        result = highlight("Docker container image", '"docker*"')
        assert "<mark>" in result
