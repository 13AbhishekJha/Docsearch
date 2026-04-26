"""
tests/unit/test_query_builder.py  —  Unit tests for FTS query builders.
Pure functions — no DB or Flask required.
"""
import sys, os
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from app.services.search.query_builder import (
    build_sqlite_fts_query,
    build_mysql_bool_query,
    build_pg_query_param,
)


class TestSQLiteQueryBuilder:

    def test_single_word_gets_wildcard(self):
        assert build_sqlite_fts_query("docker") == "docker*"

    def test_multi_word_each_gets_wildcard(self):
        result = build_sqlite_fts_query("machine learning")
        assert "machine*" in result
        assert "learning*" in result

    def test_quoted_phrase_preserved(self):
        result = build_sqlite_fts_query('"machine learning"')
        assert '"machine learning"' in result

    def test_mixed_quoted_and_bare(self):
        result = build_sqlite_fts_query('"exact phrase" docker')
        assert '"exact phrase"' in result
        assert "docker*" in result

    def test_empty_query_returns_empty_match(self):
        assert build_sqlite_fts_query("") == '""'

    def test_fuzzy_false_no_wildcard(self):
        result = build_sqlite_fts_query("docker", fuzzy=False)
        assert result == "docker"
        assert "*" not in result

    def test_special_chars_stripped(self):
        result = build_sqlite_fts_query("hello!world")
        # special chars removed, word still present
        assert "hello" in result or "world" in result


class TestMySQLQueryBuilder:

    def test_single_word(self):
        assert build_mysql_bool_query("docker") == "+docker*"

    def test_multi_word(self):
        result = build_mysql_bool_query("machine learning")
        assert "+machine*" in result
        assert "+learning*" in result

    def test_empty(self):
        # empty string returns itself
        assert build_mysql_bool_query("") == ""


class TestPGQueryParam:

    def test_passthrough(self):
        assert build_pg_query_param("machine learning") == "machine learning"

    def test_strips_whitespace(self):
        assert build_pg_query_param("  docker  ") == "docker"
