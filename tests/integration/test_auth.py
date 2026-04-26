"""
tests/integration/test_auth.py  —  Authentication and authorisation tests.
"""
from tests.conftest import MASTER


class TestAPIKeyAuth:

    def test_no_auth_returns_401(self, client):
        r = client.get("/api/v1/documents")
        assert r.status_code == 401

    def test_invalid_api_key_returns_401(self, client):
        r = client.get("/api/v1/documents", headers={"X-API-Key": "bad-key"})
        assert r.status_code == 401

    def test_valid_api_key_returns_200(self, client, auth):
        r = client.get("/api/v1/documents", headers=auth)
        assert r.status_code == 200

    def test_master_key_accepted_for_admin(self, client):
        r = client.get("/api/v1/tenants", headers={"X-API-Key": MASTER})
        assert r.status_code == 200

    def test_tenant_key_rejected_for_admin_endpoint(self, client, auth):
        r = client.post("/api/v1/tenants",
                        json={"name": "X"}, headers=auth)
        assert r.status_code == 403


class TestJWTAuth:

    def test_exchange_api_key_for_jwt(self, client, tenant):
        r = client.post("/api/v1/auth/token",
                        json={"api_key": tenant["api_key"]})
        assert r.status_code == 200
        d = r.get_json()
        assert "access_token" in d
        assert d["token_type"] == "Bearer"
        assert d["expires_in"] == 86400

    def test_bearer_token_allows_access(self, client, tenant):
        tok = client.post("/api/v1/auth/token",
                          json={"api_key": tenant["api_key"]}).get_json()["access_token"]
        r = client.get("/api/v1/documents",
                       headers={"Authorization": f"Bearer {tok}"})
        assert r.status_code == 200

    def test_invalid_token_returns_401(self, client):
        r = client.get("/api/v1/documents",
                       headers={"Authorization": "Bearer not.a.real.token"})
        assert r.status_code == 401

    def test_missing_api_key_in_token_exchange(self, client):
        r = client.post("/api/v1/auth/token", json={})
        assert r.status_code == 422

    def test_wrong_api_key_in_token_exchange(self, client):
        r = client.post("/api/v1/auth/token",
                        json={"api_key": "sk-nonexistent"})
        assert r.status_code == 401
