-- Durable agent memory, separate from LangGraph checkpoints.
--
-- Checkpoints (SQLite locally, Postgres in production) persist workflow state so
-- an interrupted turn can resume. These tables hold user-facing memory that
-- survives across conversations and can be listed, updated, and deleted.
--
-- Apply with:
--   psql "$SUPABASE_DB_URL" -f backend/migrations/0002_agent_memory.sql
--
-- The embedding column reuses the pgvector(384) dimension established by
-- 0001_rag_schema.sql and the same local FastEmbed model.

create extension if not exists vector;

create table if not exists agent_sessions (
    id uuid primary key,
    kind text not null check (kind in ('visitor', 'admin')),
    created_at timestamptz not null default now(),
    last_seen_at timestamptz not null default now(),
    metadata jsonb not null default '{}'::jsonb
);

create table if not exists agent_memory_items (
    id uuid primary key default gen_random_uuid(),
    session_id uuid not null references agent_sessions (id) on delete cascade,
    tier text not null check (tier in ('episodic', 'semantic')),
    kind text not null,
    content text not null,
    dedup_key text not null,
    embedding vector(384),
    confidence double precision not null default 0.5
        check (confidence >= 0 and confidence <= 1),
    visibility text not null default 'visitor'
        check (visibility in ('visitor', 'admin')),
    status text not null default 'active'
        check (status in ('active', 'archived', 'deleted')),
    supersedes_id uuid references agent_memory_items (id) on delete set null,
    provenance jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now()
);

-- One active item per logical key; archived successors keep history.
create unique index if not exists agent_memory_items_active_key
    on agent_memory_items (session_id, dedup_key)
    where status = 'active';

create index if not exists agent_memory_items_session_idx
    on agent_memory_items (session_id, status, tier, updated_at desc);

create index if not exists agent_memory_items_embedding_idx
    on agent_memory_items using hnsw (embedding vector_cosine_ops)
    where status = 'active' and embedding is not null;

-- Append-only audit trail. Payloads stay out of this table: only action,
-- decision, target id, and outcome are recorded.
create table if not exists agent_audit (
    id bigserial primary key,
    session_id uuid,
    action text not null,
    decision text not null,
    target text,
    outcome text not null,
    detail jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now()
);

create index if not exists agent_audit_session_idx
    on agent_audit (session_id, created_at desc);
