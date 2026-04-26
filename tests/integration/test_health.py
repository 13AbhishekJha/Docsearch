"""
tests/integration/test_health.py  —  Health and metrics endpoint tests.
"""


class TestLiveness:

    def test_status_ok(self, client):
        r = client.get("/health")
        assert r.status_code == 200
        d = r.get_json()
        assert d["status"]  == "ok"
        assert d["service"] == "DocSearch"

    def test_reports_sqlite_in_dev(self, client):
        d = client.get("/health").get_json()
        assert "sqlite" in d["db_backend"]

    def test_reports_in_memory_cache(self, client):
        d = client.get("/health").get_json()
        assert d["cache_backend"] == "in-memory"

    def test_uptime_present(self, client):
        d = client.get("/health").get_json()
        assert d["uptime_sec"] >= 0

    def test_response_time_header(self, client):
        r = client.get("/health")
        assert "X-Response-Time-Ms" in r.headers

    def test_service_header(self, client):
        r = client.get("/health")
        assert r.headers.get("X-Service") == "DocSearch"


class TestReadiness:

    def test_ready_ok(self, client):
        r = client.get("/health/ready")
        assert r.status_code == 200
        d = r.get_json()
        assert d["status"] == "ok"
        assert d["checks"]["database"]["status"] == "ok"
        assert d["checks"]["cache"]["status"]    == "ok"


class TestMetrics:

    def test_metrics_ok(self, client):
        r = client.get("/metrics")
        assert r.status_code == 200
        d = r.get_json()
        assert "documents" in d
        assert "cache"     in d
        assert "config"    in d

    def test_config_warns_sqlite(self, client):
        d = client.get("/metrics").get_json()
        assert "sqlite" in d["config"]["db_backend"].lower()
