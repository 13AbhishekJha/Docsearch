#!/usr/bin/env bash
# ─────────────────────────────────────────────────────────────────────────────
#  blue-green-deploy.sh — Zero-downtime deployment for DocSearch
#
#  Usage:
#    ./scripts/blue-green-deploy.sh          # auto-detects current slot
#    ./scripts/blue-green-deploy.sh green    # force deploy to green
#    ./scripts/blue-green-deploy.sh blue     # force deploy to blue
#
#  Flow:
#    1. Detect which slot is currently live (blue | green)
#    2. Build new image for the idle slot
#    3. Start idle slot container
#    4. Health-check idle slot (retry up to 30s)
#    5. Switch nginx upstream to idle slot (zero-downtime reload)
#    6. Stop old slot
# ─────────────────────────────────────────────────────────────────────────────

set -euo pipefail

HEALTH_URL="http://localhost:8000/health"
TIMEOUT=60
NGINX_CONF_DIR="./nginx"

# ── Detect current active slot ────────────────────────────────────────────────
current_upstream=$(grep -oP '(?<=server )api_\w+(?=:)' "${NGINX_CONF_DIR}/blue.conf" 2>/dev/null || echo "api_blue")

if [[ "$current_upstream" == "api_blue" ]]; then
    CURRENT_SLOT="blue"
    NEW_SLOT="green"
else
    CURRENT_SLOT="green"
    NEW_SLOT="blue"
fi

# Allow manual override
if [[ $# -ge 1 ]]; then
    NEW_SLOT="$1"
    CURRENT_SLOT=$( [[ "$NEW_SLOT" == "blue" ]] && echo "green" || echo "blue" )
fi

echo "──────────────────────────────────────────────────────"
echo "  DocSearch Blue-Green Deploy"
echo "  Current slot : $CURRENT_SLOT (live)"
echo "  New slot     : $NEW_SLOT     (deploying)"
echo "──────────────────────────────────────────────────────"

# ── 1. Build new image ────────────────────────────────────────────────────────
echo "[1/5] Building new image for slot: $NEW_SLOT"
docker compose build "api_${NEW_SLOT}"

# ── 2. Start new slot ─────────────────────────────────────────────────────────
echo "[2/5] Starting api_${NEW_SLOT}..."
docker compose --profile "${NEW_SLOT}" up -d "api_${NEW_SLOT}"

# ── 3. Health-check new slot ──────────────────────────────────────────────────
echo "[3/5] Waiting for api_${NEW_SLOT} to become healthy..."
container_name="docsearch_api_${NEW_SLOT}"
elapsed=0
until docker inspect --format='{{.State.Health.Status}}' "$container_name" 2>/dev/null | grep -q "healthy"; do
    if [[ $elapsed -ge $TIMEOUT ]]; then
        echo "❌  ERROR: api_${NEW_SLOT} did not become healthy within ${TIMEOUT}s"
        echo "    Rolling back — keeping $CURRENT_SLOT as active slot"
        docker compose stop "api_${NEW_SLOT}"
        exit 1
    fi
    echo "   ...waiting (${elapsed}s elapsed)"
    sleep 5
    elapsed=$((elapsed + 5))
done
echo "   ✓ api_${NEW_SLOT} is healthy"

# ── 4. Switch nginx upstream ──────────────────────────────────────────────────
echo "[4/5] Switching nginx upstream to api_${NEW_SLOT}..."
cp "${NGINX_CONF_DIR}/${NEW_SLOT}.conf" "${NGINX_CONF_DIR}/blue.conf"
docker exec docsearch_nginx nginx -t           # validate config
docker exec docsearch_nginx nginx -s reload    # hot reload — zero downtime
echo "   ✓ Nginx now routing to api_${NEW_SLOT}"

# ── 5. Stop old slot ──────────────────────────────────────────────────────────
echo "[5/5] Stopping old slot api_${CURRENT_SLOT}..."
sleep 5   # drain in-flight requests
docker compose stop "api_${CURRENT_SLOT}"

echo ""
echo "✅  Deployment complete!"
echo "   Live slot  : $NEW_SLOT"
echo "   Idle slot  : $CURRENT_SLOT (stopped, ready for next deploy)"
echo "──────────────────────────────────────────────────────"
