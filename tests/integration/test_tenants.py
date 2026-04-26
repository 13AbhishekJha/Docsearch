"""
tests/integration/test_tenants.py  —  Tenant CRUD and stats tests.
"""
from tests.conftest import MASTER


class TestCreateTenant:

    def test_create_returns_201(self, client):
        r = client.post("/api/v1/tenants",
                        json={"name": "Test Corp"},
                        headers={"X-API-Key": MASTER})
        assert r.status_code == 201

    def test_create_returns_api_key(self, client):
        r = client.post("/api/v1/tenants",
                        json={"name": "KeyTest"},
                        headers={"X-API-Key": MASTER})
        d = r.get_json()
        assert d["api_key"].startswith("sk-")

    def test_create_missing_name_returns_422(self, client):
        r = client.post("/api/v1/tenants",
                        json={},
                        headers={"X-API-Key": MASTER})
        assert r.status_code == 422

    def test_create_blank_name_returns_422(self, client):
        r = client.post("/api/v1/tenants",
                        json={"name": "   "},
                        headers={"X-API-Key": MASTER})
        assert r.status_code == 422

    def test_non_admin_cannot_create(self, client, auth):
        r = client.post("/api/v1/tenants",
                        json={"name": "Sneaky"},
                        headers=auth)
        assert r.status_code == 403


class TestGetTenant:

    def test_tenant_can_get_own_record(self, client, auth, tenant_id):
        r = client.get(f"/api/v1/tenants/{tenant_id}", headers=auth)
        assert r.status_code == 200
        assert r.get_json()["id"] == tenant_id

    def test_tenant_cannot_get_others(self, client, auth):
        r = client.get("/api/v1/tenants/other-id-xyz", headers=auth)
        assert r.status_code in (403, 404)

    def test_admin_can_get_any_tenant(self, client, tenant_id):
        r = client.get(f"/api/v1/tenants/{tenant_id}",
                       headers={"X-API-Key": MASTER})
        assert r.status_code == 200


class TestListTenants:

    def test_admin_can_list(self, client):
        r = client.get("/api/v1/tenants", headers={"X-API-Key": MASTER})
        assert r.status_code == 200
        assert isinstance(r.get_json(), list)

    def test_non_admin_cannot_list(self, client, auth):
        r = client.get("/api/v1/tenants", headers=auth)
        assert r.status_code == 403


class TestTenantStats:

    def test_stats_returns_200(self, client, auth, tenant_id):
        r = client.get(f"/api/v1/tenants/{tenant_id}/stats", headers=auth)
        assert r.status_code == 200

    def test_stats_has_expected_fields(self, client, auth, tenant_id):
        d = client.get(f"/api/v1/tenants/{tenant_id}/stats",
                       headers=auth).get_json()
        assert "total_docs"  in d
        assert "active_docs" in d
        assert "by_type"     in d

    def test_stats_forbidden_for_other_tenant(self, client, auth):
        r = client.get("/api/v1/tenants/other-id/stats", headers=auth)
        assert r.status_code in (403, 404)
