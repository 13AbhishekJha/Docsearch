"""
tests/integration/test_rate_limiting.py  —  Rate limiting tests.
"""
import pytest
import app.config as cfg
from tests.conftest import MASTER


@pytest.fixture(scope="module")
def rl_tenant(client):
    r = client.post("/api/v1/tenants",
                    json={"name": "RateLimit Tenant"},
                    headers={"X-API-Key": MASTER})
    return r.get_json()


@pytest.fixture(scope="module")
def rl_auth(rl_tenant):
    return {"X-API-Key": rl_tenant["api_key"]}


class TestSearchRateLimit:

    def test_triggers_429_when_over_limit(self, client, rl_auth):
        original = cfg.Config.RATE_LIMIT_SEARCH
        cfg.Config.RATE_LIMIT_SEARCH = 3
        try:
            statuses = [
                client.get("/api/v1/search?q=test",
                           headers=rl_auth).status_code
                for _ in range(6)
            ]
        finally:
            cfg.Config.RATE_LIMIT_SEARCH = original

        assert 429 in statuses, f"Expected 429 in {statuses}"

    def test_429_response_has_reset_at(self, client, rl_auth):
        original = cfg.Config.RATE_LIMIT_SEARCH
        cfg.Config.RATE_LIMIT_SEARCH = 1
        try:
            responses = [
                client.get("/api/v1/search?q=x", headers=rl_auth)
                for _ in range(4)
            ]
        finally:
            cfg.Config.RATE_LIMIT_SEARCH = original

        limited = [r for r in responses if r.status_code == 429]
        assert limited, "No 429 responses received"
        d = limited[0].get_json()
        assert "reset_at" in d


class TestIngestRateLimit:

    def test_triggers_429_on_ingest(self, client, rl_auth):
        original = cfg.Config.RATE_LIMIT_INGEST
        cfg.Config.RATE_LIMIT_INGEST = 2
        try:
            statuses = [
                client.post("/api/v1/documents", headers=rl_auth,
                            json={"title": f"Doc {i}", "content": "body"}).status_code
                for i in range(5)
            ]
        finally:
            cfg.Config.RATE_LIMIT_INGEST = original

        assert 429 in statuses

    def test_rate_limits_are_per_tenant(self, client):
        """Two different tenants must not share rate-limit counters."""
        r1 = client.post("/api/v1/tenants", json={"name": "RL Tenant Iso 1"},
                         headers={"X-API-Key": MASTER})
        r2 = client.post("/api/v1/tenants", json={"name": "RL Tenant Iso 2"},
                         headers={"X-API-Key": MASTER})
        key1 = r1.get_json()["api_key"]
        key2 = r2.get_json()["api_key"]

        original = cfg.Config.RATE_LIMIT_SEARCH
        cfg.Config.RATE_LIMIT_SEARCH = 2

        # Rebuild rate limiter to pick up fresh limit config
        from app.core.ratelimit.memory import MemoryRateLimiter
        from app.core import ratelimit as rl_mod
        fresh = MemoryRateLimiter()
        old_rl = rl_mod.rate_limiter
        rl_mod.rate_limiter = fresh

        try:
            # Exhaust T1 (3 requests > limit of 2)
            for _ in range(4):
                client.get("/api/v1/search?q=x", headers={"X-API-Key": key1})
            # T2 should have its own independent counter
            r_t2 = client.get("/api/v1/search?q=x", headers={"X-API-Key": key2})
        finally:
            cfg.Config.RATE_LIMIT_SEARCH = original
            rl_mod.rate_limiter = old_rl

        assert r_t2.status_code == 200, "Rate limits leaked between tenants!"
