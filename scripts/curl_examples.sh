#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
#  DocSearch — curl smoke tests & API examples
#
#  Usage:
#    chmod +x scripts/curl_examples.sh
#    ./scripts/curl_examples.sh [BASE_URL]
#
#  Default BASE_URL: http://localhost:80  (via nginx)
#  Direct to app:    http://localhost:8000
# ─────────────────────────────────────────────────────────────────────────────

BASE_URL="${1:-http://localhost:80}"
MASTER_KEY="master-key-change-in-prod"

echo "────────────────────────────────────────────────"
echo "  DocSearch API smoke tests"
echo "  Target: $BASE_URL"
echo "────────────────────────────────────────────────"

# ── Helper ────────────────────────────────────────────────────────────────────
section() { echo -e "\n\033[1;34m▶ $1\033[0m"; }
ok()      { echo "  ✓ $1"; }
fail()    { echo "  ✗ $1"; }

# ── 1. Health & liveness ──────────────────────────────────────────────────────
section "1. Health checks"

curl -sf "$BASE_URL/health" | python3 -m json.tool && ok "GET /health" || fail "GET /health"
curl -sf "$BASE_URL/health/ready" | python3 -m json.tool && ok "GET /health/ready"
curl -sf "$BASE_URL/metrics" | python3 -m json.tool && ok "GET /metrics"

# ── 2. Create tenant ──────────────────────────────────────────────────────────
section "2. Create tenant (admin)"

TENANT=$(curl -sf -X POST "$BASE_URL/api/v1/tenants" \
    -H "Content-Type: application/json" \
    -H "X-API-Key: $MASTER_KEY" \
    -d '{"name": "Acme Corp", "metadata": {"plan": "enterprise"}}')

echo "  $TENANT" | python3 -m json.tool
API_KEY=$(echo "$TENANT" | python3 -c "import sys,json; print(json.load(sys.stdin)['api_key'])")
TENANT_ID=$(echo "$TENANT" | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")

ok "Tenant created | api_key: $API_KEY"

# ── 3. Get JWT token ──────────────────────────────────────────────────────────
section "3. Exchange API key for JWT"

TOKEN_RESP=$(curl -sf -X POST "$BASE_URL/api/v1/auth/token" \
    -H "Content-Type: application/json" \
    -d "{\"api_key\": \"$API_KEY\"}")
echo "  $TOKEN_RESP" | python3 -m json.tool
JWT=$(echo "$TOKEN_RESP" | python3 -c "import sys,json; print(json.load(sys.stdin)['access_token'])")
ok "JWT token obtained"

# ── 4. Index documents ────────────────────────────────────────────────────────
section "4. Index documents (POST /api/v1/documents)"

DOC1=$(curl -sf -X POST "$BASE_URL/api/v1/documents" \
    -H "Content-Type: application/json" \
    -H "X-API-Key: $API_KEY" \
    -d '{
        "title":    "Getting Started with PostgreSQL Full-Text Search",
        "content":  "PostgreSQL provides powerful full-text search capabilities via tsvector and tsquery types. A GIN index makes queries fast even on millions of rows. The ts_rank function scores results by relevance.",
        "author":   "Alice Chen",
        "tags":     ["postgresql", "database", "fts"],
        "doc_type": "tutorial"
    }')
DOC1_ID=$(echo "$DOC1" | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
ok "Document 1 indexed | id: $DOC1_ID"

DOC2_ID=$(curl -sf -X POST "$BASE_URL/api/v1/documents" \
    -H "Content-Type: application/json" \
    -H "X-API-Key: $API_KEY" \
    -d '{
        "title":    "Redis as a Cache Layer",
        "content":  "Redis is an in-memory data structure store used as cache, session store, and message broker. LRU eviction and TTL support make it ideal for search result caching.",
        "author":   "Bob Kumar",
        "tags":     ["redis", "cache", "performance"],
        "doc_type": "article"
    }' | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
ok "Document 2 indexed | id: $DOC2_ID"

DOC3_ID=$(curl -sf -X POST "$BASE_URL/api/v1/documents" \
    -H "Content-Type: application/json" \
    -H "X-API-Key: $API_KEY" \
    -d '{
        "title":    "Docker Multi-Stage Builds",
        "content":  "Multi-stage Docker builds separate the build environment from the runtime image, reducing final image size significantly. Use COPY --from to pull only needed artifacts.",
        "author":   "Carol Diaz",
        "tags":     ["docker", "devops", "containers"],
        "doc_type": "guide"
    }' | python3 -c "import sys,json; print(json.load(sys.stdin)['id'])")
ok "Document 3 indexed | id: $DOC3_ID"

# ── 5. Retrieve document ──────────────────────────────────────────────────────
section "5. Get document by ID (GET /api/v1/documents/{id})"

curl -sf "$BASE_URL/api/v1/documents/$DOC1_ID" \
    -H "X-API-Key: $API_KEY" | python3 -m json.tool
ok "Document retrieved"

# ── 6. Full-text search ───────────────────────────────────────────────────────
section "6. Full-text search (GET /api/v1/search)"

echo "  --- Basic search ---"
curl -sf "$BASE_URL/api/v1/search?q=postgresql+database" \
    -H "X-API-Key: $API_KEY" | python3 -m json.tool

echo "  --- Fuzzy search (typo: 'postgre') ---"
curl -sf "$BASE_URL/api/v1/search?q=postgre&fuzzy=true" \
    -H "X-API-Key: $API_KEY" | python3 -m json.tool

echo "  --- Faceted search (filter by doc_type) ---"
curl -sf "$BASE_URL/api/v1/search?q=cache&doc_type=article" \
    -H "X-API-Key: $API_KEY" | python3 -m json.tool

echo "  --- Filter by author ---"
curl -sf "$BASE_URL/api/v1/search?q=docker&author=Carol" \
    -H "X-API-Key: $API_KEY" | python3 -m json.tool

echo "  --- Pagination ---"
curl -sf "$BASE_URL/api/v1/search?q=data&page=1&size=2" \
    -H "X-API-Key: $API_KEY" | python3 -m json.tool

echo "  --- Using Bearer JWT ---"
curl -sf "$BASE_URL/api/v1/search?q=redis" \
    -H "Authorization: Bearer $JWT" | python3 -m json.tool

ok "Search queries completed"

# ── 7. List documents ─────────────────────────────────────────────────────────
section "7. List all documents (GET /api/v1/documents)"

curl -sf "$BASE_URL/api/v1/documents?page=1&size=5" \
    -H "X-API-Key: $API_KEY" | python3 -m json.tool
ok "Document list retrieved"

# ── 8. Tenant stats ───────────────────────────────────────────────────────────
section "8. Tenant stats"

curl -sf "$BASE_URL/api/v1/tenants/$TENANT_ID/stats" \
    -H "X-API-Key: $API_KEY" | python3 -m json.tool
ok "Stats retrieved"

# ── 9. Delete document ────────────────────────────────────────────────────────
section "9. Delete document (DELETE /api/v1/documents/{id})"

curl -sf -X DELETE "$BASE_URL/api/v1/documents/$DOC3_ID" \
    -H "X-API-Key: $API_KEY" | python3 -m json.tool

# Verify it's gone
STATUS=$(curl -s -o /dev/null -w "%{http_code}" \
    "$BASE_URL/api/v1/documents/$DOC3_ID" \
    -H "X-API-Key: $API_KEY")
[[ "$STATUS" == "404" ]] && ok "Soft-delete confirmed (404 on GET)" || fail "Expected 404, got $STATUS"

# ── 10. Tenant isolation ──────────────────────────────────────────────────────
section "10. Tenant isolation verification"

TENANT2=$(curl -sf -X POST "$BASE_URL/api/v1/tenants" \
    -H "Content-Type: application/json" \
    -H "X-API-Key: $MASTER_KEY" \
    -d '{"name": "Competitor Corp"}')
API_KEY2=$(echo "$TENANT2" | python3 -c "import sys,json; print(json.load(sys.stdin)['api_key'])")

HITS=$(curl -sf "$BASE_URL/api/v1/search?q=postgresql+redis" \
    -H "X-API-Key: $API_KEY2" | python3 -c "import sys,json; print(json.load(sys.stdin)['total'])")
[[ "$HITS" == "0" ]] && ok "Tenant isolation confirmed (Tenant 2 sees 0 docs)" \
                      || fail "Isolation BROKEN — Tenant 2 sees $HITS docs!"

# ── 11. Auth failures ─────────────────────────────────────────────────────────
section "11. Auth failure cases"

R=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/api/v1/documents" \
    -H "X-API-Key: invalid-key")
[[ "$R" == "401" ]] && ok "Invalid API key → 401" || fail "Expected 401, got $R"

R=$(curl -s -o /dev/null -w "%{http_code}" "$BASE_URL/api/v1/tenants" \
    -H "X-API-Key: $API_KEY" -X POST \
    -H "Content-Type: application/json" -d '{"name":"x"}')
[[ "$R" == "403" ]] && ok "Non-admin create tenant → 403" || fail "Expected 403, got $R"

echo -e "\n────────────────────────────────────────────────"
echo "  All smoke tests completed"
echo "────────────────────────────────────────────────"
