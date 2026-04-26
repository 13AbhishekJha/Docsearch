"""
tests/conftest.py  —  Shared pytest fixtures and environment setup.

Sets DATABASE_URL=sqlite:///:memory: so tests run without Docker.
Production uses PostgreSQL — set via DATABASE_URL env var in .env.
"""
import os
import pytest

import tempfile

# Use a temp file (not :memory:) — avoids SQLite FTS5 corruption under
# concurrent rollbacks from rate-limit tests.  Still requires no Docker.
_tmp_db = tempfile.mktemp(suffix="_docsearch_test.db")
os.environ.setdefault("DATABASE_URL",   f"sqlite:///{_tmp_db}")
os.environ.setdefault("REDIS_URL",      "")
os.environ.setdefault("MASTER_API_KEY", "test-master-key")
os.environ.setdefault("SECRET_KEY",     "test-secret-key")

import sys
sys.path.insert(0, os.path.dirname(os.path.dirname(__file__)))


@pytest.fixture(scope="session")
def app():
    from app.factory import create_app
    application = create_app()
    application.config["TESTING"] = True
    return application


@pytest.fixture(scope="session")
def client(app):
    return app.test_client()


MASTER = "test-master-key"


@pytest.fixture(scope="session")
def tenant(client):
    r = client.post("/api/v1/tenants",
                    json={"name": "Fixture Tenant"},
                    headers={"X-API-Key": MASTER})
    assert r.status_code == 201
    return r.get_json()


@pytest.fixture(scope="session")
def auth(tenant):
    return {"X-API-Key": tenant["api_key"]}


@pytest.fixture(scope="session")
def tenant_id(tenant):
    return tenant["id"]
