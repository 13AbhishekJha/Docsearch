#!/usr/bin/env python3
"""
DocSearch Performance Benchmark
────────────────────────────────
Measures indexing throughput, search latency (p50/p95/p99),
and cache hit rate.

Usage:
    # Against running Docker stack:
    python scripts/benchmark.py --url http://localhost:80 --docs 500

    # Against local dev server:
    python scripts/benchmark.py --url http://localhost:8000 --docs 200

Requires: requests  (pip install requests)
"""
import argparse
import json
import random
import statistics
import time
import sys
import urllib.request
import urllib.error

try:
    import requests
    def _post(url, headers, json_data):
        r = requests.post(url, headers=headers, json=json_data, timeout=10)
        return r.status_code, r.json()
    def _get(url, headers):
        r = requests.get(url, headers=headers, timeout=10)
        return r.status_code, r.json()
except ImportError:
    # Fallback to stdlib urllib
    def _post(url, headers, json_data):
        data = json.dumps(json_data).encode()
        req  = urllib.request.Request(url, data=data, headers={**headers, "Content-Type": "application/json"}, method="POST")
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read())
    def _get(url, headers):
        req = urllib.request.Request(url, headers=headers, method="GET")
        with urllib.request.urlopen(req, timeout=10) as resp:
            return resp.status, json.loads(resp.read())


SAMPLE_TITLES = [
    "Introduction to {}", "Advanced {} Patterns", "Understanding {}",
    "Building Scalable {} Systems", "Deep Dive into {}",
    "Best Practices for {}", "{} in Production", "Getting Started with {}",
]
SAMPLE_TOPICS = [
    "Kubernetes", "Docker", "PostgreSQL", "Redis", "Python", "Machine Learning",
    "Microservices", "API Design", "Database Indexing", "Caching Strategies",
    "Distributed Systems", "Event Sourcing", "CQRS", "GraphQL", "gRPC",
]
SAMPLE_CONTENT = """
{topic} is a widely used technology in modern software engineering.
Teams rely on {topic} to solve complex problems at scale.
The core concepts of {topic} include performance, reliability, and maintainability.
Engineers who master {topic} can build systems that handle millions of requests.
Best practices around {topic} involve proper monitoring, testing, and documentation.
The community around {topic} continues to grow with new tools and integrations.
"""

SEARCH_QUERIES = [
    "kubernetes deployment", "redis caching", "python async",
    "database indexing", "machine learning model", "docker container",
    "api design patterns", "distributed systems scale",
    "postgre", "micros",   # fuzzy queries
]


def benchmark(base_url: str, master_key: str, n_docs: int):
    headers = {"X-API-Key": master_key}

    print("=" * 60)
    print("  DocSearch Performance Benchmark")
    print(f"  Target : {base_url}")
    print(f"  Docs   : {n_docs}")
    print("=" * 60)

    # ── 1. Create tenant ──────────────────────────────────────────────────────
    print("\n[1] Creating benchmark tenant...")
    status, data = _post(f"{base_url}/api/v1/tenants",
                         headers, {"name": "benchmark-tenant"})
    if status != 201:
        print(f"    ERROR: {status} — {data}")
        sys.exit(1)
    api_key = data["api_key"]
    tenant_id = data["id"]
    tenant_headers = {"X-API-Key": api_key}
    print(f"    Tenant: {tenant_id}")

    # ── 2. Indexing benchmark ─────────────────────────────────────────────────
    print(f"\n[2] Indexing {n_docs} documents...")
    doc_ids    = []
    index_times = []

    for i in range(n_docs):
        topic = random.choice(SAMPLE_TOPICS)
        title = random.choice(SAMPLE_TITLES).format(topic)
        content = SAMPLE_CONTENT.format(topic=topic) * random.randint(1, 3)

        t0 = time.perf_counter()
        status, doc = _post(f"{base_url}/api/v1/documents", tenant_headers, {
            "title":    title,
            "content":  content,
            "author":   f"Author {random.randint(1, 20)}",
            "tags":     random.sample(SAMPLE_TOPICS, 2),
            "doc_type": random.choice(["article", "tutorial", "guide"]),
        })
        elapsed = (time.perf_counter() - t0) * 1000

        if status == 201:
            doc_ids.append(doc["id"])
            index_times.append(elapsed)
        else:
            print(f"    WARNING: index failed {status}")

        if (i + 1) % 50 == 0:
            print(f"    Indexed {i+1}/{n_docs} docs")

    throughput = len(doc_ids) / (sum(index_times) / 1000)
    print(f"\n    ✓ Indexed {len(doc_ids)} documents")
    print(f"      Throughput : {throughput:.1f} docs/sec")
    print(f"      p50 latency: {statistics.median(index_times):.1f} ms")
    print(f"      p95 latency: {statistics.quantiles(index_times, n=20)[18]:.1f} ms")
    print(f"      p99 latency: {statistics.quantiles(index_times, n=100)[98]:.1f} ms")

    time.sleep(1)  # let FTS triggers settle

    # ── 3. Search benchmark (cold cache) ──────────────────────────────────────
    print(f"\n[3] Search benchmark — COLD CACHE ({len(SEARCH_QUERIES)} queries × 3 runs)")
    search_times = []

    for _ in range(3):
        for q in SEARCH_QUERIES:
            t0 = time.perf_counter()
            status, result = _get(
                f"{base_url}/api/v1/search?q={q}&size=10",
                tenant_headers
            )
            elapsed = (time.perf_counter() - t0) * 1000
            if status == 200:
                search_times.append(elapsed)

    if search_times:
        search_times_sorted = sorted(search_times)
        print(f"    ✓ {len(search_times)} searches completed")
        print(f"      p50 : {statistics.median(search_times):.1f} ms")
        print(f"      p95 : {search_times_sorted[int(len(search_times_sorted) * 0.95)]:.1f} ms")
        print(f"      p99 : {search_times_sorted[int(len(search_times_sorted) * 0.99)]:.1f} ms")
        print(f"      max : {max(search_times):.1f} ms")

    # ── 4. Search benchmark (warm cache) ──────────────────────────────────────
    print(f"\n[4] Search benchmark — WARM CACHE (repeat same 3 queries)")
    warm_times = []
    warm_query = SEARCH_QUERIES[0]

    for _ in range(20):
        t0 = time.perf_counter()
        _get(f"{base_url}/api/v1/search?q={warm_query}&size=10", tenant_headers)
        warm_times.append((time.perf_counter() - t0) * 1000)

    if warm_times:
        print(f"    ✓ 20 cached searches")
        print(f"      p50 : {statistics.median(warm_times):.1f} ms")
        print(f"      p95 : {sorted(warm_times)[18]:.1f} ms")
        speedup = statistics.median(search_times) / statistics.median(warm_times)
        print(f"      Cache speedup: {speedup:.1f}×")

    # ── 5. Get by ID ──────────────────────────────────────────────────────────
    if doc_ids:
        print(f"\n[5] GET /documents/{{id}} benchmark (20 fetches)")
        get_times = []
        sample_ids = random.sample(doc_ids, min(20, len(doc_ids)))
        for doc_id in sample_ids:
            t0 = time.perf_counter()
            _get(f"{base_url}/api/v1/documents/{doc_id}", tenant_headers)
            get_times.append((time.perf_counter() - t0) * 1000)
        print(f"    p50 : {statistics.median(get_times):.1f} ms")
        print(f"    p95 : {sorted(get_times)[int(len(get_times)*0.95)]:.1f} ms")

    # ── 6. Summary ────────────────────────────────────────────────────────────
    print("\n" + "=" * 60)
    print("  SUMMARY")
    print("=" * 60)
    if search_times:
        p95 = search_times_sorted[int(len(search_times_sorted) * 0.95)]
        sla = "✅ PASS" if p95 < 500 else "❌ FAIL"
        print(f"  SLA (p95 < 500ms) : {sla}  ({p95:.1f} ms)")
    print(f"  Indexing          : {throughput:.1f} docs/sec")
    print(f"  Total docs        : {len(doc_ids)}")
    print("=" * 60)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="DocSearch Benchmark")
    parser.add_argument("--url",   default="http://localhost:8000")
    parser.add_argument("--key",   default="master-key-change-in-prod",
                        help="Master API key")
    parser.add_argument("--docs",  type=int, default=200)
    args = parser.parse_args()

    benchmark(args.url, args.key, args.docs)
