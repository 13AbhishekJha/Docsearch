# DocSearch — Distributed Document Search Service

Enterprise-grade document search with multi-tenancy, full-text search,
fuzzy matching, faceted filtering, Redis caching, and blue-green deployments.

**Test result:** 205 / 205 passing · 0.11s · no Docker needed for tests

---

## Quick Start — Docker (Production)

```bash
# 1. Clone and configure
cp .env .env          # review passwords and master key

# 2. Start: PostgreSQL 16 + Redis 7 + API + Nginx
docker compose up -d

# 3. Verify health
curl http://localhost/health/ready | python3 -m json.tool

# 4. Run smoke tests
bash scripts/curl_examples.sh

# 5. Run benchmarks
python3 scripts/benchmark.py --url http://localhost --docs 500
```

> **Database:** Docker runs **PostgreSQL 16**.
> SQLite is used only in the test suite. MySQL 8 is a supported alternative.

---

## Quick Start — Tests (No Docker)

```bash
pip install Flask PyJWT        # only two deps needed

python3 run_tests.py           # all 205 tests
python3 run_tests.py unit      # unit tests only (no HTTP)
python3 run_tests.py search    # search integration tests
python3 run_tests.py iso       # tenant isolation tests
```

---

## Project Structure

```
docsearch_v2/
│
├── main.py                         Entry point (python main.py / gunicorn)
├── run_tests.py                    Standalone test runner (no pytest needed)
├── Dockerfile                      Multi-stage build (builder + runtime)
├── docker-compose.yml              postgres + redis + api_blue/green + nginx
├── requirements.txt
├── .env                            Environment config template
│
├── app/
│   ├── config.py                   All settings via env vars
│   ├── factory.py                  Flask app factory, blueprints, middleware
│   │
│   ├── models/                     Data models & validation
│   │   ├── document.py             DocumentInput, SearchParams
│   │   └── tenant.py               TenantInput
│   │
│   ├── api/                        HTTP layer — thin route handlers only
│   │   ├── documents.py            POST/GET/DELETE /api/v1/documents
│   │   ├── search.py               GET /api/v1/search
│   │   ├── tenants.py              /api/v1/tenants, /api/v1/auth/token
│   │   ├── health.py               /health, /health/ready, /metrics
│   │   ├── responses.py            Standard JSON response helpers
│   │   └── rate_guard.py           Rate-limit check helper
│   │
│   ├── core/                       Infrastructure — no business logic
│   │   ├── db/
│   │   │   ├── connection.py       Per-backend connection pools
│   │   │   ├── helpers.py          Unified execute/fetchone/fetchall
│   │   │   ├── init.py             Schema bootstrap entry point
│   │   │   ├── schema_sqlite.py    SQLite FTS5 schema (tests/dev only)
│   │   │   └── utils.py            new_id(), now_iso()
│   │   ├── cache/
│   │   │   ├── memory.py           Thread-safe LRU + TTL dict
│   │   │   ├── redis_backend.py    Redis 7 cache (production)
│   │   │   └── keys.py             Cache key builders
│   │   ├── auth/
│   │   │   ├── tokens.py           JWT create / decode
│   │   │   ├── resolvers.py        Tenant lookup from API key or JWT
│   │   │   └── decorators.py       @require_auth, @require_admin
│   │   ├── queue/
│   │   │   └── indexing_queue.py   Async index queue + worker thread
│   │   └── ratelimit/
│   │       ├── memory.py           In-process per-tenant counters
│   │       └── redis_limiter.py    Redis INCR+EXPIREAT (multi-replica)
│   │
│   └── services/                   Business logic — no Flask imports
│       ├── document/
│       │   ├── crud.py             DocumentCRUD: index, get, delete, list
│       │   ├── writer.py           DB INSERT/UPDATE per backend
│       │   ├── normaliser.py       Row → clean dict (JSON decode, bool cast)
│       │   └── queue_handlers.py   Async task handler registration
│       ├── search/
│       │   ├── engine.py           Cache + dispatch + timing (façade)
│       │   ├── sqlite_search.py    FTS5 (tests/dev)
│       │   ├── postgres_search.py  tsvector + GIN + ts_headline (prod)
│       │   ├── mysql_search.py     MATCH…AGAINST (alternative prod)
│       │   ├── query_builder.py    FTS query string builders per backend
│       │   ├── highlighter.py      Python <mark> highlighter (MySQL fallback)
│       │   └── facets.py           GROUP BY → {doc_type: …, author: …}
│       └── tenant/
│           └── service.py          TenantService: create, get, stats
│
├── tests/
│   ├── conftest.py                 pytest fixtures (temp SQLite DB)
│   ├── unit/
│   │   ├── test_models.py          DocumentInput, SearchParams, TenantInput
│   │   ├── test_query_builder.py   SQLite/MySQL/PG query builders
│   │   └── test_normaliser_highlighter.py
│   └── integration/
│       ├── test_health.py
│       ├── test_auth.py
│       ├── test_tenants.py
│       ├── test_documents.py
│       ├── test_search.py
│       ├── test_isolation.py       Tenant data isolation (security critical)
│       └── test_rate_limiting.py
│
├── scripts/
│   ├── init_postgres.sql           PostgreSQL schema + GIN indexes + triggers
│   ├── blue-green-deploy.sh        Zero-downtime deploy (5 steps)
│   ├── benchmark.py                Throughput + p50/p95/p99 latency
│   └── curl_examples.sh            Full API smoke test
│
├── nginx/
│   ├── nginx.conf                  Reverse proxy, rate limit zones, gzip
│   ├── blue.conf                   Active upstream (api_blue)
│   └── green.conf                  Idle upstream (api_green)
│
└── docs/
    └── architecture.md             Full architecture + production readiness
```

---

## API Reference

### Authentication

```bash
# API key (service-to-service)
curl -H "X-API-Key: sk-your-key" ...

# Bearer JWT
TOKEN=$(curl -s -X POST http://localhost/api/v1/auth/token \
  -H "Content-Type: application/json" \
  -d '{"api_key":"sk-your-key"}' | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
curl -H "Authorization: Bearer $TOKEN" ...
```

### Endpoints

| Method | Path | Description |
|---|---|---|
| `POST` | `/api/v1/documents` | Index / upsert a document |
| `GET` | `/api/v1/documents` | List documents (paginated) |
| `GET` | `/api/v1/documents/{id}` | Retrieve a document |
| `DELETE` | `/api/v1/documents/{id}` | Soft-delete a document |
| `GET` | `/api/v1/search?q=…` | Full-text search |
| `POST` | `/api/v1/tenants` | Create tenant *(admin)* |
| `GET` | `/api/v1/tenants/{id}/stats` | Document counts |
| `POST` | `/api/v1/auth/token` | Exchange API key → JWT |
| `GET` | `/health` | Liveness probe |
| `GET` | `/health/ready` | Readiness probe |
| `GET` | `/metrics` | Operational metrics |

### Search Parameters

| Param | Default | Description |
|---|---|---|
| `q` | required | Query. Supports `"quoted phrases"` |
| `page` | 1 | Result page |
| `size` | 10 | Per page (max 100) |
| `doc_type` | — | Exact filter: article, tutorial, guide… |
| `author` | — | Partial match |
| `tags` | — | Comma-separated tag filter |
| `fuzzy` | true | Prefix + trigram matching |
| `highlight` | true | `<mark>` tags in `_snippet` |

### Example Search Response

```json
{
  "total": 42,
  "page": 1,
  "size": 10,
  "took_ms": 14.2,
  "_from_cache": false,
  "hits": [
    {
      "id": "550e8400-...",
      "title": "PostgreSQL Full-Text Search",
      "_score": 0.075643,
      "_snippet": "...provides <mark>tsvector</mark> and <mark>tsquery</mark>...",
      "doc_type": "tutorial",
      "author": "Alice Chen",
      "tags": ["postgresql", "database"]
    }
  ],
  "facets": {
    "doc_type": { "tutorial": 18, "article": 15, "guide": 9 },
    "author":   { "Alice Chen": 22, "Bob Roy": 12 }
  }
}
```

---

## Database Backends

| Context | Backend | How to activate |
|---|---|---|
| `docker compose up` | **PostgreSQL 16** | default — `DATABASE_URL=postgresql://…` |
| Alternative production | **MySQL 8** | `DATABASE_URL=mysql+pymysql://…` |
| Tests / local dev | **SQLite** (FTS5) | `DATABASE_URL=sqlite:///docsearch.db` |

No code changes when switching — the service layer auto-detects the backend
from `DATABASE_URL` and dispatches to `postgres_search.py`, `mysql_search.py`,
or `sqlite_search.py` accordingly.

---

## Blue-Green Deployment

```bash
./scripts/blue-green-deploy.sh

# Steps automated:
# 1. Build new image for idle slot
# 2. Start idle container
# 3. Health-check until healthy (60s timeout)
# 4. Switch nginx upstream via hot reload (zero dropped connections)
# 5. Drain 5s → stop old slot
# Auto-rollback if health check fails
```

---

## Environment Variables

| Variable | Default | Notes |
|---|---|---|
| `DATABASE_URL` | `sqlite:///docsearch.db` | ⚠ Set to `postgresql://…` in production |
| `REDIS_URL` | *(empty)* | Set to `redis://:pass@redis:6379/0` for production |
| `MASTER_API_KEY` | `master-key-change-in-prod` | Change before deploying |
| `SECRET_KEY` | *(random)* | Set a stable value for JWT signing |
| `RATE_LIMIT_SEARCH` | `100` | Requests/min per tenant |
| `RATE_LIMIT_INGEST` | `50` | Requests/min per tenant |
| `CACHE_TTL_SECONDS` | `300` | Search result cache TTL |
| `ASYNC_INDEXING` | `false` | Queue writes for background processing |

---

## Architecture

See [`docs/architecture.md`](docs/architecture.md) for the full design document:
system diagram, data flows, PostgreSQL FTS strategy (tsvector + GIN + ts_rank_cd),
cache invalidation rules, tenant isolation model, production readiness analysis,
scalability plan, and cost optimisation.
