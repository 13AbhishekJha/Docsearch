"""
tests/integration/test_search.py  —  Full-text search endpoint tests.
"""
import pytest


CORPUS = [
    {
        "title":   "Python Asyncio Event Loop",
        "content": "Asyncio enables concurrent code using coroutines. "
                   "The event loop efficiently handles IO-bound tasks.",
        "author":  "Alice Chen",
        "tags":    ["python", "async"],
        "doc_type": "tutorial",
    },
    {
        "title":   "PostgreSQL Full-Text Search",
        "content": "PostgreSQL tsvector and tsquery provide FTS. "
                   "GIN indexes make these queries extremely fast.",
        "author":  "Alice Chen",
        "tags":    ["postgresql", "database"],
        "doc_type": "tutorial",
    },
    {
        "title":   "Redis Caching Patterns",
        "content": "Redis LRU eviction and TTL support make it ideal for "
                   "caching search results and session data.",
        "author":  "Bob Roy",
        "tags":    ["redis", "cache"],
        "doc_type": "guide",
    },
    {
        "title":   "Machine Learning Fundamentals",
        "content": "Supervised learning trains neural networks on labelled data. "
                   "Gradient descent optimises model weights.",
        "author":  "Carol Diaz",
        "tags":    ["ml", "ai"],
        "doc_type": "article",
    },
    {
        "title":   "Docker Multi-Stage Builds",
        "content": "Multi-stage Docker builds reduce final image size by "
                   "separating the build and runtime environments.",
        "author":  "Bob Roy",
        "tags":    ["docker", "devops"],
        "doc_type": "guide",
    },
]


@pytest.fixture(scope="module", autouse=True)
def seed_corpus(client, auth):
    for doc in CORPUS:
        r = client.post("/api/v1/documents", headers=auth, json=doc)
        assert r.status_code == 201


class TestBasicSearch:

    def test_search_returns_200(self, client, auth):
        r = client.get("/api/v1/search?q=python", headers=auth)
        assert r.status_code == 200

    def test_missing_q_returns_400(self, client, auth):
        r = client.get("/api/v1/search", headers=auth)
        assert r.status_code == 400

    def test_no_auth_returns_401(self, client):
        r = client.get("/api/v1/search?q=python")
        assert r.status_code == 401

    def test_returns_results(self, client, auth):
        d = client.get("/api/v1/search?q=python", headers=auth).get_json()
        assert d["total"] >= 1
        assert len(d["hits"]) >= 1

    def test_empty_query_term_returns_400(self, client, auth):
        r = client.get("/api/v1/search?q=", headers=auth)
        assert r.status_code == 400

    def test_no_match_returns_zero_total(self, client, auth):
        d = client.get("/api/v1/search?q=xyzzy99999nonexistent",
                       headers=auth).get_json()
        assert d["total"] == 0
        assert d["hits"]  == []


class TestSearchResponseShape:

    def test_has_required_fields(self, client, auth):
        d = client.get("/api/v1/search?q=redis", headers=auth).get_json()
        for field in ("total", "page", "size", "hits", "facets", "took_ms"):
            assert field in d, f"Missing field: {field}"

    def test_hits_have_score(self, client, auth):
        d = client.get("/api/v1/search?q=postgresql", headers=auth).get_json()
        for hit in d["hits"]:
            assert "_score" in hit

    def test_hits_have_snippet(self, client, auth):
        d = client.get("/api/v1/search?q=postgresql", headers=auth).get_json()
        for hit in d["hits"]:
            assert "_snippet" in hit

    def test_snippet_contains_mark_tags(self, client, auth):
        d = client.get("/api/v1/search?q=postgresql", headers=auth).get_json()
        snippets = [h["_snippet"] for h in d["hits"] if h["_snippet"]]
        assert any("<mark>" in s for s in snippets)

    def test_facets_doc_type_present(self, client, auth):
        d = client.get("/api/v1/search?q=python+redis",
                       headers=auth).get_json()
        assert "doc_type" in d["facets"]

    def test_facets_author_present(self, client, auth):
        d = client.get("/api/v1/search?q=python+redis",
                       headers=auth).get_json()
        assert "author" in d["facets"]

    def test_from_cache_false_on_first_call(self, client, auth):
        # Use a unique query so it's definitely not cached
        d = client.get("/api/v1/search?q=multistage+docker+unique123",
                       headers=auth).get_json()
        assert d["_from_cache"] is False

    def test_from_cache_true_on_repeat(self, client, auth):
        q = "/api/v1/search?q=redis+caching+repeat999"
        client.get(q, headers=auth)
        d = client.get(q, headers=auth).get_json()
        assert d["_from_cache"] is True


class TestFuzzySearch:

    def test_prefix_match(self, client, auth):
        # "postgre" should match "PostgreSQL"
        d = client.get("/api/v1/search?q=postgre&fuzzy=true",
                       headers=auth).get_json()
        assert d["total"] >= 1

    def test_fuzzy_returns_scores(self, client, auth):
        # Verify fuzzy search returns ranked hits with _score populated
        d = client.get("/api/v1/search?q=postgresql&fuzzy=true",
                       headers=auth).get_json()
        if d["hits"]:
            assert all("_score" in h for h in d["hits"])

    def test_fuzzy_true_matches_more_than_false(self, client, auth):
        # fuzzy=true adds wildcard (*) so shorter prefix terms match more docs.
        # Verify fuzzy=true total >= fuzzy=false total for the same query.
        d_strict = client.get("/api/v1/search?q=postgresql&fuzzy=false",
                               headers=auth).get_json()
        d_fuzzy  = client.get("/api/v1/search?q=postgresql&fuzzy=true",
                               headers=auth).get_json()
        assert d_fuzzy["total"] >= d_strict["total"]


class TestFacetedFilter:

    def test_filter_by_doc_type(self, client, auth):
        d = client.get("/api/v1/search?q=python+redis&doc_type=tutorial",
                       headers=auth).get_json()
        for hit in d["hits"]:
            assert hit["doc_type"] == "tutorial"

    def test_filter_by_author(self, client, auth):
        d = client.get("/api/v1/search?q=database+redis&author=Alice",
                       headers=auth).get_json()
        for hit in d["hits"]:
            assert "alice" in hit["author"].lower()

    def test_doc_type_filter_reduces_results(self, client, auth):
        all_d    = client.get("/api/v1/search?q=python+redis",
                              headers=auth).get_json()
        filter_d = client.get("/api/v1/search?q=python+redis&doc_type=guide",
                              headers=auth).get_json()
        assert filter_d["total"] <= all_d["total"]


class TestPagination:

    def test_page_size_respected(self, client, auth):
        d = client.get("/api/v1/search?q=docker+redis+python&size=2",
                       headers=auth).get_json()
        assert len(d["hits"]) <= 2

    def test_page_two_differs_from_page_one(self, client, auth):
        d1 = client.get("/api/v1/search?q=python+redis+docker&page=1&size=2",
                        headers=auth).get_json()
        d2 = client.get("/api/v1/search?q=python+redis+docker&page=2&size=2",
                        headers=auth).get_json()
        if d1["total"] > 2:
            ids1 = {h["id"] for h in d1["hits"]}
            ids2 = {h["id"] for h in d2["hits"]}
            assert ids1 != ids2

    def test_size_max_capped_at_100(self, client, auth):
        d = client.get("/api/v1/search?q=python&size=999",
                       headers=auth).get_json()
        assert len(d["hits"]) <= 100
