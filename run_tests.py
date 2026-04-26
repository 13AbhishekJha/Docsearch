#!/usr/bin/env python3
"""
run_tests.py  —  Standalone test runner (no pytest required).

Runs all unit and integration tests against an in-process Flask app
backed by a temporary SQLite database.  No Docker, no external services.

Usage:
    python run_tests.py           # all tests
    python run_tests.py unit      # unit tests only
    python run_tests.py integ     # integration tests only
    python run_tests.py search    # search tests only
"""
import os
import sys
import time
import tempfile
import traceback

# ── Environment must be set before any app imports ─────────────────────────
_tmp_db = tempfile.mktemp(suffix="_test.db")
os.environ["DATABASE_URL"]   = f"sqlite:///{_tmp_db}"
os.environ["REDIS_URL"]      = ""
os.environ["MASTER_API_KEY"] = "test-master-key"
os.environ["SECRET_KEY"]     = "test-secret-key"

sys.path.insert(0, os.path.dirname(__file__))

# ── Test framework ──────────────────────────────────────────────────────────

PASS = "\033[32m✓\033[0m"
FAIL = "\033[31m✗\033[0m"
HEAD = "\033[1;34m"
END  = "\033[0m"

_results = {"pass": 0, "fail": 0, "errors": []}


def check(name: str, condition: bool, detail: str = "") -> None:
    if condition:
        print(f"  {PASS} {name}")
        _results["pass"] += 1
    else:
        msg = f"  {FAIL} {name}" + (f"  [{detail}]" if detail else "")
        print(msg)
        _results["fail"] += 1
        _results["errors"].append(name)


def section(title: str) -> None:
    print(f"\n{HEAD}══ {title} ══{END}")


# ── App setup ───────────────────────────────────────────────────────────────

from app.factory import create_app

app    = create_app()
client = app.test_client()
MASTER = "test-master-key"

# Create the main test tenant once
_r = client.post("/api/v1/tenants", json={"name": "TestMain"},
                 headers={"X-API-Key": MASTER})
_t = _r.get_json()
AUTH = {"X-API-Key": _t["api_key"]}
TID  = _t["id"]


# ════════════════════════════════════════════════════════════════════════════
# UNIT TESTS  (no HTTP calls)
# ════════════════════════════════════════════════════════════════════════════

def run_unit_tests():
    section("UNIT — Models")
    from app.models.document import DocumentInput, SearchParams
    from app.models.tenant   import TenantInput

    i = DocumentInput.from_dict({"title": "T", "content": "C"})
    check("valid doc has no errors",          i.validate() == [])
    check("default doc_type is article",      i.doc_type == "article")
    check("default language is en",           i.language == "en")
    check("default tags is empty list",       i.tags == [])
    check("default metadata is empty dict",   i.metadata == {})

    check("missing title gives error",
          any("title" in e for e in DocumentInput.from_dict({"content": "C"}).validate()))
    check("missing content gives error",
          any("content" in e for e in DocumentInput.from_dict({"title": "T"}).validate()))
    check("blank title gives error",
          any("title" in e for e in DocumentInput.from_dict({"title": "  ", "content": "C"}).validate()))
    check("both missing gives two errors",
          len(DocumentInput.from_dict({}).validate()) == 2)

    i2 = DocumentInput.from_dict({"title": "T", "content": "C", "id": "stable-123"})
    check("caller-supplied id is preserved",  i2.id == "stable-123")
    check("tags list preserved",
          DocumentInput.from_dict({"title": "T", "content": "C", "tags": ["a", "b"]}).tags == ["a", "b"])

    p = SearchParams.from_request_args({"q": "test", "size": "999"}, "t1")
    check("size capped at 100",               p.size == 100)
    check("page defaults to 1",              p.page == 1)
    check("fuzzy defaults to True",          p.fuzzy is True)
    check("highlight defaults to True",       p.highlight is True)

    p2 = SearchParams.from_request_args({"q": "x", "tags": "py,docker,go"}, "t1")
    check("tags parsed from CSV",             p2.tags == ["py", "docker", "go"])

    p3 = SearchParams.from_request_args({"q": "x", "tags": "  "}, "t1")
    check("blank tags returns None",          p3.tags is None)

    p4 = SearchParams.from_request_args({"q": "x", "fuzzy": "false", "highlight": "false"}, "t1")
    check("fuzzy=false respected",            p4.fuzzy is False)
    check("highlight=false respected",        p4.highlight is False)

    ti = TenantInput.from_dict({"name": ""})
    check("blank tenant name gives error",    len(ti.validate()) > 0)
    check("valid tenant name passes",         TenantInput.from_dict({"name": "Acme"}).validate() == [])

    section("UNIT — Query Builders")
    from app.services.search.query_builder import (
        build_sqlite_fts_query, build_mysql_bool_query, build_pg_query_param
    )

    check("single word gets wildcard",        build_sqlite_fts_query("docker") == "docker*")
    check("multi-word each gets wildcard",    build_sqlite_fts_query("machine learning") == "machine* learning*")
    check("quoted phrase preserved",          '"machine learning"' in build_sqlite_fts_query('"machine learning"'))
    check("mixed phrase+bare word",
          '"exact"' in build_sqlite_fts_query('"exact" docker') and "docker*" in build_sqlite_fts_query('"exact" docker'))
    check("empty returns empty match expr",   build_sqlite_fts_query("") == '""')
    check("fuzzy=False has no wildcard",      "*" not in build_sqlite_fts_query("docker", fuzzy=False))
    check("special chars stripped",          build_sqlite_fts_query("hello!world") != "")

    check("mysql single word",                build_mysql_bool_query("docker") == "+docker*")
    check("mysql multi word has both tokens",
          "+machine*" in build_mysql_bool_query("machine learning") and
          "+learning*" in build_mysql_bool_query("machine learning"))
    check("mysql empty returns empty",        build_mysql_bool_query("") == "")
    check("pg passthrough strips whitespace", build_pg_query_param("  docker  ") == "docker")

    section("UNIT — Row Normaliser")
    from app.services.document.normaliser import normalise, normalise_many

    check("tags JSON string decoded",
          normalise({"tags": '["py","docker"]', "metadata": "{}"})["tags"] == ["py", "docker"])
    check("tags native list unchanged",
          normalise({"tags": ["py"], "metadata": {}})["tags"] == ["py"])
    check("metadata JSON string decoded",
          normalise({"tags": "[]", "metadata": '{"k": "v"}'})["metadata"] == {"k": "v"})
    check("metadata dict unchanged",
          normalise({"tags": [], "metadata": {"k": "v"}})["metadata"] == {"k": "v"})
    check("is_deleted 0 casts to False",
          normalise({"tags": "[]", "metadata": "{}", "is_deleted": 0})["is_deleted"] is False)
    check("is_deleted 1 casts to True",
          normalise({"tags": "[]", "metadata": "{}", "is_deleted": 1})["is_deleted"] is True)
    check("is_active 0 casts to False",
          normalise({"tags": "[]", "metadata": "{}", "is_active": 0})["is_active"] is False)
    check("broken tags JSON falls back to []",
          normalise({"tags": "NOT_JSON", "metadata": "{}"})["tags"] == [])
    check("broken metadata JSON falls back to {}",
          normalise({"tags": "[]", "metadata": "BROKEN"})["metadata"] == {})
    check("None row returns None",            normalise(None) is None)

    rows = [{"tags": '["a"]', "metadata": "{}"}, {"tags": '["b"]', "metadata": "{}"}]
    result = normalise_many(rows)
    check("normalise_many returns list",      len(result) == 2)
    check("normalise_many decodes each row",  result[0]["tags"] == ["a"] and result[1]["tags"] == ["b"])

    section("UNIT — Highlighter")
    from app.services.search.highlighter import highlight

    check("wraps matched word with mark tags",
          "<mark>docker</mark>" in highlight("This is a docker container.", "docker"))
    check("matching is case-insensitive",
          "<mark>" in highlight("Docker is great.", "docker"))
    check("no match produces no mark tags",
          "<mark>" not in highlight("Nothing to see here.", "xyzzy99999"))
    check("empty content returns empty string",  highlight("", "docker") == "")
    check("empty query returns content fragment", "<mark>" not in highlight("Some content.", ""))
    check("strips FTS metacharacters from query",
          "<mark>" in highlight("Docker container image", '"docker*"'))
    check("fragment length is bounded",
          len(highlight("word " * 200, "word")) < 1500)

    section("UNIT — Cache Keys")
    from app.core.cache.keys import search_key, doc_key, tenant_prefix

    k1 = search_key("t1", "python", 1, 10, None, None)
    k2 = search_key("t1", "python", 1, 10, None, None)
    k3 = search_key("t1", "python", 2, 10, None, None)
    check("same args produce same key",       k1 == k2)
    check("different page produces diff key", k1 != k3)
    check("key includes tenant prefix",       k1.startswith("search:t1:"))

    check("doc_key format correct",           doc_key("t1", "doc1") == "doc:t1:doc1")
    check("tenant_prefix format correct",     tenant_prefix("t1") == "search:t1:")

    section("UNIT — In-Memory Cache")
    from app.core.cache.memory import MemoryCache

    c = MemoryCache(ttl=2, max_size=3)
    c.set("k1", {"val": 1})
    c.set("k2", {"val": 2})
    check("set then get returns value",       c.get("k1") == {"val": 1})
    check("missing key returns None",         c.get("missing") is None)

    c.delete("k1")
    check("deleted key returns None",         c.get("k1") is None)

    c.set("a:x", 1); c.set("a:y", 2); c.set("b:z", 3)
    removed = c.invalidate_prefix("a:")
    check("prefix invalidation removes matching keys",  removed == 2)
    check("prefix invalidation keeps non-matching",     c.get("b:z") == 3)

    stats = c.stats()
    check("stats has backend field",          "backend" in stats)
    check("stats has hit_rate",               "hit_rate" in stats)


# ════════════════════════════════════════════════════════════════════════════
# INTEGRATION TESTS  (Flask test client + SQLite)
# ════════════════════════════════════════════════════════════════════════════

def run_health_tests():
    section("INTEGRATION — Health & Metrics")

    r = client.get("/health")
    d = r.get_json()
    check("GET /health returns 200",          r.status_code == 200)
    check("status field is ok",               d["status"] == "ok")
    check("service field is DocSearch",       d["service"] == "DocSearch")
    check("db_backend advertises sqlite",     "sqlite" in d["db_backend"])
    check("cache_backend is in-memory",       d["cache_backend"] == "in-memory")
    check("uptime_sec is non-negative",       d.get("uptime_sec", -1) >= 0)
    check("version field present",            "version" in d)
    check("X-Response-Time-Ms header set",    "X-Response-Time-Ms" in r.headers)
    check("X-Service header set",             r.headers.get("X-Service") == "DocSearch")
    check("X-Version header set",             "X-Version" in r.headers)

    rd = client.get("/health/ready")
    check("GET /health/ready returns 200",    rd.status_code == 200)
    body = rd.get_json()
    check("readiness status is ok",           body["status"] == "ok")
    check("database check is ok",             body["checks"]["database"]["status"] == "ok")
    check("cache check is ok",                body["checks"]["cache"]["status"] == "ok")
    check("db backend named in check",        "backend" in body["checks"]["database"])

    m = client.get("/metrics").get_json()
    check("GET /metrics returns 200",         client.get("/metrics").status_code == 200)
    check("metrics has documents count",      "documents" in m)
    check("metrics has active_tenants",       "active_tenants" in m)
    check("metrics has cache section",        "cache" in m)
    check("config shows sqlite warning",      "sqlite" in m["config"]["db_backend"].lower())
    check("config shows rate limits",         "rate_limit_search" in m["config"])

    check("GET / returns 200",                client.get("/").status_code == 200)
    check("root response has endpoints map",  "endpoints" in client.get("/").get_json())
    check("unknown path returns 404",         client.get("/nonexistent-xyz-abc").status_code == 404)
    check("OPTIONS request returns 200",      client.options("/api/v1/documents").status_code == 200)


def run_auth_tests():
    section("INTEGRATION — Authentication")

    check("no credentials → 401",
          client.get("/api/v1/documents").status_code == 401)
    check("invalid API key → 401",
          client.get("/api/v1/documents", headers={"X-API-Key": "sk-invalid"}).status_code == 401)
    check("valid API key → 200",
          client.get("/api/v1/documents", headers=AUTH).status_code == 200)
    check("master key accepted for admin endpoint",
          client.get("/api/v1/tenants", headers={"X-API-Key": MASTER}).status_code == 200)
    check("tenant key rejected for admin create → 403",
          client.post("/api/v1/tenants", json={"name": "x"}, headers=AUTH).status_code == 403)

    # JWT token exchange
    r = client.post("/api/v1/auth/token", json={"api_key": _t["api_key"]})
    check("POST /auth/token returns 200",     r.status_code == 200)
    d = r.get_json()
    check("response has access_token",        "access_token" in d)
    check("token_type is Bearer",             d["token_type"] == "Bearer")
    check("expires_in is 24h",               d["expires_in"] == 86400)
    check("tenant_id in response",            "tenant_id" in d)

    tok = d["access_token"]
    check("Bearer token grants access",
          client.get("/api/v1/documents", headers={"Authorization": f"Bearer {tok}"}).status_code == 200)
    check("malformed Bearer → 401",
          client.get("/api/v1/documents", headers={"Authorization": "Bearer not.real.jwt"}).status_code == 401)
    check("Bearer missing token → 401",
          client.get("/api/v1/documents", headers={"Authorization": "Bearer"}).status_code == 401)

    check("missing api_key in token request → 422",
          client.post("/api/v1/auth/token", json={}).status_code == 422)
    check("wrong api_key in token request → 401",
          client.post("/api/v1/auth/token", json={"api_key": "sk-fake"}).status_code == 401)
    check("empty body in token request → 422",
          client.post("/api/v1/auth/token").status_code == 422)


def run_tenant_tests():
    section("INTEGRATION — Tenant Management")

    r = client.post("/api/v1/tenants", json={"name": "Acme Corp"},
                    headers={"X-API-Key": MASTER})
    check("create tenant returns 201",        r.status_code == 201)
    d = r.get_json()
    check("response has id field",            "id" in d)
    check("api_key starts with sk-",          d["api_key"].startswith("sk-"))
    check("name matches input",               d["name"] == "Acme Corp")
    check("created_at is present",            "created_at" in d)

    check("create with missing name → 422",
          client.post("/api/v1/tenants", json={}, headers={"X-API-Key": MASTER}).status_code == 422)
    check("create with blank name → 422",
          client.post("/api/v1/tenants", json={"name": "  "}, headers={"X-API-Key": MASTER}).status_code == 422)
    check("create with no body → 422",
          client.post("/api/v1/tenants", headers={"X-API-Key": MASTER}).status_code == 422)
    check("create with no auth → 403",
          client.post("/api/v1/tenants", json={"name": "X"}).status_code == 403)

    check("GET /tenants (admin) returns 200",
          client.get("/api/v1/tenants", headers={"X-API-Key": MASTER}).status_code == 200)
    check("GET /tenants returns a list",
          isinstance(client.get("/api/v1/tenants", headers={"X-API-Key": MASTER}).get_json(), list))
    check("GET /tenants (non-admin) → 403",
          client.get("/api/v1/tenants", headers=AUTH).status_code == 403)

    r2 = client.get(f"/api/v1/tenants/{TID}", headers=AUTH)
    check("tenant can GET own record",        r2.status_code == 200)
    check("returned id matches",              r2.get_json()["id"] == TID)
    check("admin can GET any tenant",
          client.get(f"/api/v1/tenants/{TID}", headers={"X-API-Key": MASTER}).status_code == 200)
    check("tenant cannot GET another tenant's record",
          client.get("/api/v1/tenants/other-uuid-xyz", headers=AUTH).status_code in (403, 404))

    s = client.get(f"/api/v1/tenants/{TID}/stats", headers=AUTH).get_json()
    check("stats endpoint returns 200",       client.get(f"/api/v1/tenants/{TID}/stats", headers=AUTH).status_code == 200)
    check("stats has total_docs",             "total_docs" in s)
    check("stats has active_docs",            "active_docs" in s)
    check("stats has total_bytes",            "total_bytes" in s)
    check("stats has by_type dict",           isinstance(s.get("by_type"), dict))
    check("stats forbidden for other tenant",
          client.get("/api/v1/tenants/other-uuid/stats", headers=AUTH).status_code in (403, 404))


def run_document_crud_tests():
    section("INTEGRATION — Document CRUD")

    # Index
    r = client.post("/api/v1/documents", headers=AUTH, json={
        "title":    "PostgreSQL Full-Text Search",
        "content":  "PostgreSQL provides tsvector and tsquery for full-text search. GIN indexes are fast.",
        "author":   "Alice Chen",
        "tags":     ["postgresql", "database", "fts"],
        "doc_type": "tutorial",
        "metadata": {"version": "16"},
    })
    check("POST /documents returns 201",      r.status_code == 201)
    d = r.get_json()
    DOC_ID = d["id"]
    check("id is present",                    bool(DOC_ID))
    check("title matches input",              d["title"] == "PostgreSQL Full-Text Search")
    check("tenant_id matches authenticated",  d["tenant_id"] == TID)
    check("author preserved",                 d["author"] == "Alice Chen")
    check("tags preserved as list",           d["tags"] == ["postgresql", "database", "fts"])
    check("doc_type preserved",               d["doc_type"] == "tutorial")

    # Validation errors
    check("missing title → 422",
          client.post("/api/v1/documents", headers=AUTH, json={"content": "c"}).status_code == 422)
    check("missing content → 422",
          client.post("/api/v1/documents", headers=AUTH, json={"title": "t"}).status_code == 422)
    check("blank title → 422",
          client.post("/api/v1/documents", headers=AUTH, json={"title": "  ", "content": "c"}).status_code == 422)
    check("blank content → 422",
          client.post("/api/v1/documents", headers=AUTH, json={"title": "t", "content": "  "}).status_code == 422)
    check("no JSON body → 422",
          client.post("/api/v1/documents", headers=AUTH).status_code == 422)
    check("no auth → 401",
          client.post("/api/v1/documents", json={"title": "t", "content": "c"}).status_code == 401)

    # Upsert with stable ID
    client.post("/api/v1/documents", headers=AUTH,
                json={"title": "Version 1", "content": "first", "id": "stable-doc-001"})
    r_up = client.post("/api/v1/documents", headers=AUTH,
                       json={"title": "Version 2", "content": "second", "id": "stable-doc-001"})
    check("upsert with stable id returns 201",    r_up.status_code == 201)
    check("upsert preserves the same id",         r_up.get_json()["id"] == "stable-doc-001")

    # Get
    r = client.get(f"/api/v1/documents/{DOC_ID}", headers=AUTH)
    check("GET /documents/{id} returns 200",  r.status_code == 200)
    d2 = r.get_json()
    check("returned id matches",              d2["id"] == DOC_ID)
    check("tags returned as list",            isinstance(d2["tags"], list))
    check("metadata returned as dict",        isinstance(d2.get("metadata"), dict))
    check("is_deleted is False",              d2.get("is_deleted") is False)

    # Second GET should be cache-assisted
    r2 = client.get(f"/api/v1/documents/{DOC_ID}", headers=AUTH)
    check("repeat GET still returns 200",     r2.status_code == 200)

    check("GET nonexistent id → 404",
          client.get("/api/v1/documents/does-not-exist-abc", headers=AUTH).status_code == 404)
    check("GET without auth → 401",
          client.get(f"/api/v1/documents/{DOC_ID}").status_code == 401)

    # Delete
    r_d = client.post("/api/v1/documents", headers=AUTH,
                      json={"title": "Delete Me", "content": "to be removed"})
    del_id = r_d.get_json()["id"]

    r_del = client.delete(f"/api/v1/documents/{del_id}", headers=AUTH)
    check("DELETE returns 200",               r_del.status_code == 200)
    check("response has id field",            r_del.get_json()["id"] == del_id)
    check("GET after delete → 404",
          client.get(f"/api/v1/documents/{del_id}", headers=AUTH).status_code == 404)
    check("DELETE nonexistent → 404",
          client.delete("/api/v1/documents/nonexistent", headers=AUTH).status_code == 404)
    check("DELETE without auth → 401",
          client.delete(f"/api/v1/documents/{DOC_ID}").status_code == 401)

    # List
    for i in range(4):
        client.post("/api/v1/documents", headers=AUTH,
                    json={"title": f"List Doc {i}", "content": f"content number {i}"})

    r_list = client.get("/api/v1/documents", headers=AUTH)
    check("GET /documents returns 200",       r_list.status_code == 200)
    body = r_list.get_json()
    check("response has total field",         "total" in body)
    check("response has page field",          "page" in body)
    check("response has size field",          "size" in body)
    check("response has items list",          isinstance(body["items"], list))
    check("total is positive integer",        isinstance(body["total"], int) and body["total"] > 0)

    paged = client.get("/api/v1/documents?size=2&page=1", headers=AUTH).get_json()
    check("size=2 returns at most 2 items",   len(paged["items"]) <= 2)

    check("GET /documents without auth → 401",
          client.get("/api/v1/documents").status_code == 401)


def run_search_tests():
    section("INTEGRATION — Search")

    # Create a dedicated tenant + corpus so search tests are isolated
    r_t = client.post("/api/v1/tenants", json={"name": "SearchTenant"},
                      headers={"X-API-Key": MASTER})
    S_AUTH = {"X-API-Key": r_t.get_json()["api_key"]}

    corpus = [
        {"title": "Python Asyncio Event Loop",
         "content": "Python asyncio enables concurrent coroutines. The event loop handles IO-bound tasks efficiently.",
         "author": "Alice Chen", "tags": ["python", "async"], "doc_type": "tutorial"},
        {"title": "PostgreSQL Full-Text Search",
         "content": "PostgreSQL tsvector and tsquery provide fast full-text search. GIN indexes enable efficient ranking.",
         "author": "Alice Chen", "tags": ["postgresql", "database"], "doc_type": "tutorial"},
        {"title": "Redis Caching Patterns",
         "content": "Redis LRU eviction and TTL expiry make it ideal for caching search results and session data.",
         "author": "Bob Roy", "tags": ["redis", "cache"], "doc_type": "guide"},
        {"title": "Machine Learning Fundamentals",
         "content": "Supervised learning trains neural networks on labelled data. Gradient descent optimises weights.",
         "author": "Carol Diaz", "tags": ["ml", "ai"], "doc_type": "article"},
        {"title": "Docker Multi-Stage Builds",
         "content": "Docker multi-stage builds reduce final image size by separating build and runtime environments.",
         "author": "Bob Roy", "tags": ["docker", "devops"], "doc_type": "guide"},
    ]
    for doc in corpus:
        assert client.post("/api/v1/documents", headers=S_AUTH, json=doc).status_code == 201

    # Basic search behaviour
    r = client.get("/api/v1/search?q=python+asyncio", headers=S_AUTH)
    check("GET /search returns 200",          r.status_code == 200)
    d = r.get_json()
    check("total is at least 1",              d["total"] >= 1)
    check("hits is a list",                   isinstance(d["hits"], list))
    check("_from_cache is False on first hit",d["_from_cache"] is False)
    check("took_ms is present",               "took_ms" in d)
    check("took_ms is a number",              isinstance(d["took_ms"], (int, float)))

    check("missing q → 400",
          client.get("/api/v1/search", headers=S_AUTH).status_code == 400)
    check("empty q → 400",
          client.get("/api/v1/search?q=", headers=S_AUTH).status_code == 400)
    check("no auth → 401",
          client.get("/api/v1/search?q=python").status_code == 401)
    check("no-match query → total 0",
          client.get("/api/v1/search?q=xyzzy99999nonexistent", headers=S_AUTH).get_json()["total"] == 0)

    # Response shape
    d2 = client.get("/api/v1/search?q=postgresql", headers=S_AUTH).get_json()
    check("facets field present",             "facets" in d2)
    check("facets.doc_type present",          "doc_type" in d2["facets"])
    check("facets.author present",            "author" in d2["facets"])
    check("all hits have _score",             all("_score" in h for h in d2["hits"]))
    check("all hits have _snippet",           all("_snippet" in h for h in d2["hits"]))
    snips = [h["_snippet"] for h in d2["hits"] if h["_snippet"]]
    check("at least one snippet has mark tags", any("<mark>" in s for s in snips))
    check("hits have title field",            all("title" in h for h in d2["hits"]))
    check("hits have author field",           all("author" in h for h in d2["hits"]))
    check("hits have doc_type field",         all("doc_type" in h for h in d2["hits"]))
    check("hits have tags list",              all(isinstance(h.get("tags"), list) for h in d2["hits"]))

    # Fuzzy prefix search
    d_f = client.get("/api/v1/search?q=postgre&fuzzy=true", headers=S_AUTH).get_json()
    check("fuzzy prefix 'postgre' matches PostgreSQL", d_f["total"] >= 1)

    d_strict = client.get("/api/v1/search?q=postgresql&fuzzy=false", headers=S_AUTH).get_json()
    d_fuzzy  = client.get("/api/v1/search?q=postgresql&fuzzy=true",  headers=S_AUTH).get_json()
    check("fuzzy=true total >= fuzzy=false total", d_fuzzy["total"] >= d_strict["total"])

    # Facet filtering
    d_tf = client.get("/api/v1/search?q=python+redis&doc_type=tutorial", headers=S_AUTH).get_json()
    check("doc_type filter applied",          all(h["doc_type"] == "tutorial" for h in d_tf["hits"]))

    d_af = client.get("/api/v1/search?q=python+postgres&author=Alice", headers=S_AUTH).get_json()
    check("author filter applied (case-insensitive)",
          all("alice" in h["author"].lower() for h in d_af["hits"]))

    d_fr = client.get("/api/v1/search?q=python+redis&doc_type=guide", headers=S_AUTH).get_json()
    d_all = client.get("/api/v1/search?q=python+redis", headers=S_AUTH).get_json()
    check("doc_type filter reduces result set", d_fr["total"] <= d_all["total"])

    # Pagination
    d_p1 = client.get("/api/v1/search?q=python+redis+docker&page=1&size=2", headers=S_AUTH).get_json()
    check("size=2 returns at most 2 hits",    len(d_p1["hits"]) <= 2)
    check("page field matches request",       d_p1["page"] == 1)

    if d_p1["total"] > 2:
        d_p2 = client.get("/api/v1/search?q=python+redis+docker&page=2&size=2", headers=S_AUTH).get_json()
        ids1 = {h["id"] for h in d_p1["hits"]}
        ids2 = {h["id"] for h in d_p2["hits"]}
        check("page 2 has different docs than page 1", ids1.isdisjoint(ids2))

    d_big = client.get("/api/v1/search?q=python&size=999", headers=S_AUTH).get_json()
    check("size capped at 100",               len(d_big["hits"]) <= 100)

    # Cache behaviour
    cache_q = "/api/v1/search?q=redis+caching+unique_cache_test_9999"
    client.get(cache_q, headers=S_AUTH)
    d_c2 = client.get(cache_q, headers=S_AUTH).get_json()
    check("repeat query served from cache",   d_c2["_from_cache"] is True)

    # Writing invalidates cache
    cache_q2 = "/api/v1/search?q=redis+unique_invalidation_test_8888"
    client.get(cache_q2, headers=S_AUTH)
    client.post("/api/v1/documents", headers=S_AUTH,
                json={"title": "CacheInvalidation", "content": "redis unique invalidation test"})
    d_inv = client.get(cache_q2, headers=S_AUTH).get_json()
    check("write invalidates search cache",   d_inv["_from_cache"] is False)


def run_isolation_tests():
    section("INTEGRATION — Tenant Data Isolation")

    r_a = client.post("/api/v1/tenants", json={"name": "IsoTenantA"}, headers={"X-API-Key": MASTER})
    r_b = client.post("/api/v1/tenants", json={"name": "IsoTenantB"}, headers={"X-API-Key": MASTER})
    KA = {"X-API-Key": r_a.get_json()["api_key"]}
    KB = {"X-API-Key": r_b.get_json()["api_key"]}

    # Seed a distinctive doc under Tenant A
    secret = "SuperUniqueSecretDocumentOnlyForTenantAlpha_ZZZ999"
    client.post("/api/v1/documents", headers=KA,
                json={"title": secret, "content": "top secret confidential"})

    # Tenant B search — must return 0
    r_search = client.get(f"/api/v1/search?q={secret}", headers=KB)
    check("Tenant B cannot find Tenant A docs via search",
          r_search.get_json()["total"] == 0)

    # Seed docs in both tenants
    client.post("/api/v1/documents", headers=KA,
                json={"title": "Alpha private data", "content": "alpha alpha alpha"})
    client.post("/api/v1/documents", headers=KB,
                json={"title": "Beta private data",  "content": "beta beta beta"})

    r_ba = client.get("/api/v1/search?q=beta+beta+beta",  headers=KA).get_json()
    r_ab = client.get("/api/v1/search?q=alpha+alpha+alpha", headers=KB).get_json()
    check("Tenant A cannot see Tenant B documents",  r_ba["total"] == 0)
    check("Tenant B cannot see Tenant A documents",  r_ab["total"] == 0)

    # Get by ID isolation
    r_priv = client.post("/api/v1/documents", headers=KA,
                         json={"title": "Private A", "content": "sensitive"})
    priv_id = r_priv.get_json()["id"]
    check("Tenant B GET of Tenant A doc → 404",
          client.get(f"/api/v1/documents/{priv_id}", headers=KB).status_code == 404)

    # Delete isolation
    check("Tenant B cannot delete Tenant A doc → 404",
          client.delete(f"/api/v1/documents/{priv_id}", headers=KB).status_code == 404)

    # Verify doc still exists for Tenant A after B's failed delete
    check("Tenant A doc survives isolation delete attempt",
          client.get(f"/api/v1/documents/{priv_id}", headers=KA).status_code == 200)

    # List isolation
    list_a = {d["id"] for d in client.get("/api/v1/documents", headers=KA).get_json()["items"]}
    list_b = {d["id"] for d in client.get("/api/v1/documents", headers=KB).get_json()["items"]}
    check("List returns no overlap between tenants",  list_a.isdisjoint(list_b))
    check("All items in Tenant A list belong to A",
          all(d["tenant_id"] == r_a.get_json()["id"]
              for d in client.get("/api/v1/documents", headers=KA).get_json()["items"]))


def run_rate_limit_tests():
    section("INTEGRATION — Rate Limiting")

    import app.config as cfg
    from app.core.ratelimit.memory import MemoryRateLimiter
    from app.core import ratelimit as rl_mod

    # Create a fresh tenant for rate-limit tests
    r_rl = client.post("/api/v1/tenants", json={"name": "RL Tenant"},
                       headers={"X-API-Key": MASTER})
    RL_AUTH = {"X-API-Key": r_rl.get_json()["api_key"]}

    saved_rl = rl_mod.rate_limiter

    # Search rate limit
    cfg.Config.RATE_LIMIT_SEARCH = 3
    rl_mod.rate_limiter = MemoryRateLimiter()
    statuses = [
        client.get("/api/v1/search?q=test", headers=RL_AUTH).status_code
        for _ in range(7)
    ]
    rl_mod.rate_limiter = saved_rl
    cfg.Config.RATE_LIMIT_SEARCH = 100
    check("search rate limit triggers 429",   429 in statuses, str(statuses))

    # 429 response body contains reset_at
    cfg.Config.RATE_LIMIT_SEARCH = 1
    rl_mod.rate_limiter = MemoryRateLimiter()
    responses = [client.get("/api/v1/search?q=x", headers=RL_AUTH) for _ in range(4)]
    rl_mod.rate_limiter = saved_rl
    cfg.Config.RATE_LIMIT_SEARCH = 100
    limited = [r for r in responses if r.status_code == 429]
    check("429 response body has error field",  limited and "error" in limited[0].get_json())
    check("429 response body has reset_at",     limited and "reset_at" in limited[0].get_json())

    # Ingest rate limit
    cfg.Config.RATE_LIMIT_INGEST = 2
    rl_mod.rate_limiter = MemoryRateLimiter()
    ingest_statuses = [
        client.post("/api/v1/documents", headers=RL_AUTH,
                    json={"title": f"RLDoc{i}", "content": "body"}).status_code
        for i in range(6)
    ]
    rl_mod.rate_limiter = saved_rl
    cfg.Config.RATE_LIMIT_INGEST = 50
    check("ingest rate limit triggers 429",   429 in ingest_statuses, str(ingest_statuses))

    # Per-tenant isolation — exhausting T1 must not affect T2
    r_t1 = client.post("/api/v1/tenants", json={"name": "RL_T1"}, headers={"X-API-Key": MASTER}).get_json()
    r_t2 = client.post("/api/v1/tenants", json={"name": "RL_T2"}, headers={"X-API-Key": MASTER}).get_json()
    cfg.Config.RATE_LIMIT_SEARCH = 2
    iso_rl = MemoryRateLimiter()
    rl_mod.rate_limiter = iso_rl
    for _ in range(5):
        client.get("/api/v1/search?q=x", headers={"X-API-Key": r_t1["api_key"]})
    r_t2_resp = client.get("/api/v1/search?q=x", headers={"X-API-Key": r_t2["api_key"]})
    rl_mod.rate_limiter = saved_rl
    cfg.Config.RATE_LIMIT_SEARCH = 100
    check("rate limits are per-tenant (T2 unaffected by T1)",
          r_t2_resp.status_code == 200, r_t2_resp.status_code)


# ════════════════════════════════════════════════════════════════════════════
# RUNNER
# ════════════════════════════════════════════════════════════════════════════

SUITES = {
    "unit":    [run_unit_tests],
    "health":  [run_health_tests],
    "auth":    [run_auth_tests],
    "tenants": [run_tenant_tests],
    "crud":    [run_document_crud_tests],
    "search":  [run_search_tests],
    "iso":     [run_isolation_tests],
    "rl":      [run_rate_limit_tests],
}

ALL_SUITES = [
    run_unit_tests,
    run_health_tests,
    run_auth_tests,
    run_tenant_tests,
    run_document_crud_tests,
    run_search_tests,
    run_isolation_tests,
    run_rate_limit_tests,
]

if __name__ == "__main__":
    arg = sys.argv[1] if len(sys.argv) > 1 else "all"

    print(f"\n\033[1mDocSearch Test Suite\033[0m  (SQLite in-process — no Docker needed)\n")
    t0 = time.perf_counter()

    if arg == "all":
        for suite in ALL_SUITES:
            try:
                suite()
            except Exception:
                print(f"\n\033[31mSUITE CRASH:\033[0m")
                traceback.print_exc()
                _results["fail"] += 1
    elif arg in SUITES:
        for suite in SUITES[arg]:
            suite()
    else:
        print(f"Unknown suite '{arg}'. Options: all, {', '.join(SUITES)}")
        sys.exit(1)

    elapsed = round(time.perf_counter() - t0, 2)

    # Cleanup temp db
    try:
        os.unlink(_tmp_db)
    except Exception:
        pass

    p = _results["pass"]
    f = _results["fail"]
    colour = "\033[32m" if f == 0 else "\033[31m"

    print(f"\n{'═'*46}")
    print(f"  Ran {p + f} tests in {elapsed}s")
    print(f"  {colour}{p} passed  |  {f} failed\033[0m")
    if _results["errors"]:
        print(f"\n  Failed tests:")
        for e in _results["errors"]:
            print(f"    - {e}")
    print(f"{'═'*46}\n")

    sys.exit(0 if f == 0 else 1)
