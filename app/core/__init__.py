"""
app/core  —  Infrastructure layer.

Sub-packages
────────────
  db/         Database connections, helpers, schema init, utils
  cache/      Redis cache backend + in-memory fallback
  auth/       JWT tokens, tenant resolvers, Flask decorators
  queue/      Async indexing queue (in-process; upgrade to Celery in prod)
  ratelimit/  Per-tenant sliding-window limiters (Redis or in-memory)
"""
