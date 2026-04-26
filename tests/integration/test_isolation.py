"""
tests/integration/test_isolation.py  —  Tenant data isolation tests.

These tests verify that Tenant A's documents are completely invisible
to Tenant B — the most critical security property of the system.
"""
import pytest
from tests.conftest import MASTER


@pytest.fixture(scope="module")
def tenant_a(client):
    r = client.post("/api/v1/tenants",
                    json={"name": "Isolation Tenant A"},
                    headers={"X-API-Key": MASTER})
    return r.get_json()


@pytest.fixture(scope="module")
def tenant_b(client):
    r = client.post("/api/v1/tenants",
                    json={"name": "Isolation Tenant B"},
                    headers={"X-API-Key": MASTER})
    return r.get_json()


@pytest.fixture(scope="module")
def auth_a(tenant_a):
    return {"X-API-Key": tenant_a["api_key"]}


@pytest.fixture(scope="module")
def auth_b(tenant_b):
    return {"X-API-Key": tenant_b["api_key"]}


class TestSearchIsolation:

    def test_tenant_b_cannot_find_tenant_a_docs(self, client, auth_a, auth_b):
        secret = "SuperSecretDocumentOnlyForTenantA_XYZ999"
        client.post("/api/v1/documents", headers=auth_a,
                    json={"title": secret, "content": "confidential"})

        r = client.get(f"/api/v1/search?q={secret}", headers=auth_b)
        assert r.status_code == 200
        assert r.get_json()["total"] == 0, "Cross-tenant data leak in search!"

    def test_each_tenant_only_sees_own_docs(self, client, auth_a, auth_b):
        client.post("/api/v1/documents", headers=auth_a,
                    json={"title": "Alpha Doc", "content": "alpha content alpha"})
        client.post("/api/v1/documents", headers=auth_b,
                    json={"title": "Beta Doc", "content": "beta content beta"})

        # Tenant A searches for beta — should find nothing
        ra = client.get("/api/v1/search?q=beta+content",  headers=auth_a).get_json()
        # Tenant B searches for alpha — should find nothing
        rb = client.get("/api/v1/search?q=alpha+content", headers=auth_b).get_json()

        assert ra["total"] == 0, "Tenant A can see Tenant B's docs!"
        assert rb["total"] == 0, "Tenant B can see Tenant A's docs!"


class TestDocumentGetIsolation:

    def test_tenant_b_cannot_get_tenant_a_doc_by_id(self, client, auth_a, auth_b):
        r = client.post("/api/v1/documents", headers=auth_a,
                        json={"title": "Private", "content": "secret data"})
        doc_id = r.get_json()["id"]

        r2 = client.get(f"/api/v1/documents/{doc_id}", headers=auth_b)
        assert r2.status_code == 404, "Cross-tenant doc GET succeeded — isolation broken!"

    def test_tenant_b_cannot_delete_tenant_a_doc(self, client, auth_a, auth_b):
        r = client.post("/api/v1/documents", headers=auth_a,
                        json={"title": "DoNotDelete", "content": "stay alive"})
        doc_id = r.get_json()["id"]

        r2 = client.delete(f"/api/v1/documents/{doc_id}", headers=auth_b)
        assert r2.status_code == 404

        # Verify original tenant can still retrieve it
        r3 = client.get(f"/api/v1/documents/{doc_id}", headers=auth_a)
        assert r3.status_code == 200


class TestListIsolation:

    def test_list_only_returns_own_tenant_docs(self, client, auth_a, auth_b,
                                               tenant_a, tenant_b):
        r_a = client.get("/api/v1/documents", headers=auth_a).get_json()
        r_b = client.get("/api/v1/documents", headers=auth_b).get_json()

        ids_a = {d["id"] for d in r_a["items"]}
        ids_b = {d["id"] for d in r_b["items"]}

        assert ids_a.isdisjoint(ids_b), \
            f"Overlapping doc IDs between tenants: {ids_a & ids_b}"

        for doc in r_a["items"]:
            assert doc["tenant_id"] == tenant_a["id"]
        for doc in r_b["items"]:
            assert doc["tenant_id"] == tenant_b["id"]
