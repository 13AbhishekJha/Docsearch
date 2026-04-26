-- ─────────────────────────────────────────────────────────────────────────────
--  DocSearch — PostgreSQL Schema
--
--  Run automatically by Docker on first postgres start via
--  /docker-entrypoint-initdb.d/01_init.sql
--
--  NOTE: SQLite is used ONLY in the test suite (in-memory).
--        Production MUST use PostgreSQL (this file) or MySQL (see bottom).
-- ─────────────────────────────────────────────────────────────────────────────

-- Enable required extensions
CREATE EXTENSION IF NOT EXISTS "uuid-ossp";   -- uuid_generate_v4()
CREATE EXTENSION IF NOT EXISTS pg_trgm;       -- trigram similarity for fuzzy search

-- ── Tenants ───────────────────────────────────────────────────────────────────
CREATE TABLE IF NOT EXISTS tenants (
    id          UUID PRIMARY KEY DEFAULT uuid_generate_v4(),
    name        TEXT NOT NULL,
    api_key     TEXT NOT NULL UNIQUE,
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    is_active   BOOLEAN NOT NULL DEFAULT TRUE,
    metadata    JSONB DEFAULT '{}'
);

CREATE INDEX IF NOT EXISTS idx_tenants_api_key ON tenants(api_key);

-- ── Documents ─────────────────────────────────────────────────────────────────
-- PRODUCTION NOTE:
--   For 10M+ documents consider RANGE partitioning by tenant_id or created_at:
--
--   CREATE TABLE documents (...)
--   PARTITION BY LIST (tenant_id);
--
--   CREATE TABLE documents_tenant_<id>
--   PARTITION OF documents FOR VALUES IN ('<tenant-uuid>');
--
--   This gives tenant-level isolation AND massively reduces index size
--   per search query (partition pruning).

CREATE TABLE IF NOT EXISTS documents (
    id          UUID NOT NULL DEFAULT uuid_generate_v4(),
    tenant_id   UUID NOT NULL REFERENCES tenants(id) ON DELETE CASCADE,
    title       TEXT NOT NULL,
    content     TEXT NOT NULL,
    author      TEXT,
    tags        TEXT[] DEFAULT '{}',           -- native Postgres array
    source_url  TEXT,
    doc_type    TEXT DEFAULT 'article',
    language    TEXT DEFAULT 'en',
    created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    is_deleted  BOOLEAN NOT NULL DEFAULT FALSE,
    metadata    JSONB DEFAULT '{}',
    -- tsvector column: pre-computed weighted FTS vector
    -- title weighted A (highest), content weighted B, author/tags weighted C
    search_vector TSVECTOR GENERATED ALWAYS AS (
        setweight(to_tsvector('english', coalesce(title,   '')), 'A') ||
        setweight(to_tsvector('english', coalesce(content, '')), 'B') ||
        setweight(to_tsvector('english', coalesce(author,  '')), 'C') ||
        setweight(to_tsvector('english', coalesce(array_to_string(tags, ' '), '')), 'C')
    ) STORED,
    PRIMARY KEY (id, tenant_id)
);

-- ── Indexes ───────────────────────────────────────────────────────────────────

-- Primary FTS index: GIN on pre-computed tsvector (fast, ~3x faster than real-time)
CREATE INDEX IF NOT EXISTS idx_docs_search_vector
    ON documents USING GIN(search_vector);

-- Trigram index for fuzzy / LIKE / ILIKE queries
-- Supports: WHERE title % 'machne lerning'  (pg_trgm similarity)
CREATE INDEX IF NOT EXISTS idx_docs_title_trgm
    ON documents USING GIN(title gin_trgm_ops);

-- B-tree indexes for filtering / sorting
CREATE INDEX IF NOT EXISTS idx_docs_tenant      ON documents(tenant_id);
CREATE INDEX IF NOT EXISTS idx_docs_tenant_type ON documents(tenant_id, doc_type)
    WHERE is_deleted = FALSE;
CREATE INDEX IF NOT EXISTS idx_docs_tenant_ts   ON documents(tenant_id, created_at DESC)
    WHERE is_deleted = FALSE;
CREATE INDEX IF NOT EXISTS idx_docs_author      ON documents(tenant_id, author)
    WHERE is_deleted = FALSE;

-- GIN index on tags array for fast @> queries: WHERE tags @> ARRAY['python']
CREATE INDEX IF NOT EXISTS idx_docs_tags
    ON documents USING GIN(tags);

-- ── Auto-update updated_at ────────────────────────────────────────────────────
CREATE OR REPLACE FUNCTION update_updated_at_column()
RETURNS TRIGGER AS $$
BEGIN
    NEW.updated_at = NOW();
    RETURN NEW;
END;
$$ LANGUAGE plpgsql;

DROP TRIGGER IF EXISTS trg_docs_updated_at ON documents;
CREATE TRIGGER trg_docs_updated_at
    BEFORE UPDATE ON documents
    FOR EACH ROW EXECUTE FUNCTION update_updated_at_column();

-- ── Async index queue ─────────────────────────────────────────────────────────
-- Used when ASYNC_INDEXING=true; background worker drains this table.
-- Production: replace with Redis queue or Celery broker.
CREATE TABLE IF NOT EXISTS index_queue (
    id           BIGSERIAL PRIMARY KEY,
    doc_id       UUID NOT NULL,
    tenant_id    UUID NOT NULL,
    operation    TEXT NOT NULL CHECK (operation IN ('index','delete','update')),
    payload      JSONB,
    status       TEXT NOT NULL DEFAULT 'pending'
                     CHECK (status IN ('pending','processing','done','failed')),
    attempts     SMALLINT DEFAULT 0,
    created_at   TIMESTAMPTZ NOT NULL DEFAULT NOW(),
    processed_at TIMESTAMPTZ
);

CREATE INDEX IF NOT EXISTS idx_queue_pending
    ON index_queue(status, created_at)
    WHERE status = 'pending';

-- ── Seed: default admin tenant (useful for first-run curl tests) ──────────────
INSERT INTO tenants (id, name, api_key)
VALUES (
    'a0000000-0000-0000-0000-000000000001',
    'Demo Tenant',
    'sk-demo-tenant-api-key-change-in-prod'
)
ON CONFLICT DO NOTHING;


-- ─────────────────────────────────────────────────────────────────────────────
--  MySQL / MariaDB equivalent (reference — not executed here)
-- ─────────────────────────────────────────────────────────────────────────────
-- CREATE TABLE documents (
--     id          CHAR(36)     NOT NULL DEFAULT (UUID()),
--     tenant_id   CHAR(36)     NOT NULL,
--     title       TEXT         NOT NULL,
--     content     LONGTEXT     NOT NULL,
--     author      VARCHAR(255),
--     tags        JSON         DEFAULT ('[]'),
--     doc_type    VARCHAR(50)  DEFAULT 'article',
--     created_at  DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3),
--     updated_at  DATETIME(3)  NOT NULL DEFAULT CURRENT_TIMESTAMP(3)
--                              ON UPDATE CURRENT_TIMESTAMP(3),
--     is_deleted  TINYINT(1)   NOT NULL DEFAULT 0,
--     metadata    JSON         DEFAULT ('{}'),
--     FULLTEXT KEY ft_search (title, content, author),   -- MySQL FTS
--     PRIMARY KEY (id, tenant_id),
--     INDEX idx_tenant (tenant_id),
--     INDEX idx_type   (tenant_id, doc_type)
-- ) ENGINE=InnoDB DEFAULT CHARSET=utf8mb4;
