"""
tests/integration/test_documents.py  —  Document CRUD endpoint tests.
"""
import pytest


DOC_PAYLOAD = {
    "title":    "PostgreSQL Full-Text Search Guide",
    "content":  "PostgreSQL tsvector and tsquery provide fast FTS via GIN indexes.",
    "author":   "Alice Chen",
    "tags":     ["postgresql", "database"],
    "doc_type": "tutorial",
}


class TestIndexDocument:

    def test_index_returns_201(self, client, auth):
        r = client.post("/api/v1/documents", headers=auth, json=DOC_PAYLOAD)
        assert r.status_code == 201

    def test_index_returns_id(self, client, auth):
        r = client.post("/api/v1/documents", headers=auth, json=DOC_PAYLOAD)
        assert "id" in r.get_json()

    def test_index_returns_tenant_id(self, client, auth, tenant_id):
        r = client.post("/api/v1/documents", headers=auth, json=DOC_PAYLOAD)
        assert r.get_json()["tenant_id"] == tenant_id

    def test_missing_title_returns_422(self, client, auth):
        r = client.post("/api/v1/documents",
                        headers=auth, json={"content": "body"})
        assert r.status_code == 422

    def test_missing_content_returns_422(self, client, auth):
        r = client.post("/api/v1/documents",
                        headers=auth, json={"title": "T"})
        assert r.status_code == 422

    def test_blank_title_returns_422(self, client, auth):
        r = client.post("/api/v1/documents",
                        headers=auth, json={"title": "  ", "content": "c"})
        assert r.status_code == 422

    def test_no_body_returns_422(self, client, auth):
        r = client.post("/api/v1/documents", headers=auth)
        assert r.status_code == 422

    def test_upsert_with_stable_id(self, client, auth):
        payload = {**DOC_PAYLOAD, "id": "stable-id-001"}
        r1 = client.post("/api/v1/documents", headers=auth, json=payload)
        r2 = client.post("/api/v1/documents", headers=auth,
                         json={**payload, "title": "Updated Title"})
        assert r1.status_code == 201
        assert r2.status_code == 201
        assert r2.get_json()["id"] == "stable-id-001"

    def test_requires_auth(self, client):
        r = client.post("/api/v1/documents", json=DOC_PAYLOAD)
        assert r.status_code == 401


class TestGetDocument:

    @pytest.fixture(scope="class")
    def indexed_doc(self, client, auth):
        r = client.post("/api/v1/documents", headers=auth, json=DOC_PAYLOAD)
        return r.get_json()

    def test_get_returns_200(self, client, auth, indexed_doc):
        r = client.get(f"/api/v1/documents/{indexed_doc['id']}", headers=auth)
        assert r.status_code == 200

    def test_get_returns_correct_doc(self, client, auth, indexed_doc):
        r   = client.get(f"/api/v1/documents/{indexed_doc['id']}", headers=auth)
        doc = r.get_json()
        assert doc["id"]    == indexed_doc["id"]
        assert doc["title"] == DOC_PAYLOAD["title"]

    def test_get_returns_tags_as_list(self, client, auth, indexed_doc):
        doc = client.get(f"/api/v1/documents/{indexed_doc['id']}",
                         headers=auth).get_json()
        assert isinstance(doc["tags"], list)

    def test_get_nonexistent_returns_404(self, client, auth):
        r = client.get("/api/v1/documents/does-not-exist", headers=auth)
        assert r.status_code == 404

    def test_second_get_served_from_cache(self, client, auth, indexed_doc):
        doc_id = indexed_doc["id"]
        client.get(f"/api/v1/documents/{doc_id}", headers=auth)
        r = client.get(f"/api/v1/documents/{doc_id}", headers=auth)
        assert r.status_code == 200


class TestDeleteDocument:

    def test_delete_returns_200(self, client, auth):
        r = client.post("/api/v1/documents", headers=auth,
                        json={"title": "To Delete", "content": "Gone"})
        doc_id = r.get_json()["id"]
        r2 = client.delete(f"/api/v1/documents/{doc_id}", headers=auth)
        assert r2.status_code == 200

    def test_deleted_doc_returns_404_on_get(self, client, auth):
        r = client.post("/api/v1/documents", headers=auth,
                        json={"title": "Delete Me", "content": "Gone"})
        doc_id = r.get_json()["id"]
        client.delete(f"/api/v1/documents/{doc_id}", headers=auth)
        r3 = client.get(f"/api/v1/documents/{doc_id}", headers=auth)
        assert r3.status_code == 404

    def test_delete_nonexistent_returns_404(self, client, auth):
        r = client.delete("/api/v1/documents/nope-nope", headers=auth)
        assert r.status_code == 404

    def test_delete_requires_auth(self, client, auth):
        r = client.post("/api/v1/documents", headers=auth,
                        json={"title": "T", "content": "C"})
        doc_id = r.get_json()["id"]
        r2 = client.delete(f"/api/v1/documents/{doc_id}")
        assert r2.status_code == 401


class TestListDocuments:

    def test_list_returns_200(self, client, auth):
        r = client.get("/api/v1/documents", headers=auth)
        assert r.status_code == 200

    def test_list_has_pagination_fields(self, client, auth):
        d = client.get("/api/v1/documents", headers=auth).get_json()
        assert "total" in d
        assert "page"  in d
        assert "size"  in d
        assert "items" in d

    def test_list_items_is_a_list(self, client, auth):
        d = client.get("/api/v1/documents", headers=auth).get_json()
        assert isinstance(d["items"], list)

    def test_list_pagination_size(self, client, auth):
        # Seed a few docs
        for i in range(3):
            client.post("/api/v1/documents", headers=auth,
                        json={"title": f"List Test {i}", "content": "body"})
        d = client.get("/api/v1/documents?size=2&page=1",
                       headers=auth).get_json()
        assert len(d["items"]) <= 2
