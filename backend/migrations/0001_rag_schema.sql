-- Hybrid RAG schema: sources, documents, chunks, BM25 term statistics,
-- ingestion runs, and bounded retrieval audit records.
--
-- Apply with:
--   psql "$SUPABASE_DB_URL" -f backend/migrations/0001_rag_schema.sql
-- or through the Supabase migration tooling.
--
-- The embedding dimension is part of the contract. Changing the model requires
-- a new migration that rewrites rag_chunks.embedding and reindexes every chunk.

create extension if not exists vector;

create table if not exists rag_sources (
    id uuid primary key default gen_random_uuid(),
    source_type text not null check (source_type in ('resume', 'github')),
    external_id text not null,
    label text not null,
    uri text,
    metadata jsonb not null default '{}'::jsonb,
    last_ingested_at timestamptz,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (source_type, external_id)
);

create table if not exists rag_documents (
    id uuid primary key default gen_random_uuid(),
    source_id uuid not null references rag_sources (id) on delete cascade,
    external_id text not null,
    title text not null,
    uri text,
    content_hash text not null,
    metadata jsonb not null default '{}'::jsonb,
    created_at timestamptz not null default now(),
    updated_at timestamptz not null default now(),
    unique (source_id, external_id)
);

-- Identical content inside one source is deduplicated at the document level.
create unique index if not exists rag_documents_source_hash_key
    on rag_documents (source_id, content_hash);

create table if not exists rag_chunks (
    id uuid primary key default gen_random_uuid(),
    document_id uuid not null references rag_documents (id) on delete cascade,
    chunk_index integer not null check (chunk_index >= 0),
    kind text not null,
    title text,
    content text not null check (length(content) > 0),
    content_hash text not null,
    token_count integer not null check (token_count > 0),
    metadata jsonb not null default '{}'::jsonb,
    embedding vector(384),
    tsv tsvector generated always as (
        to_tsvector('english', coalesce(title, '') || ' ' || content)
    ) stored,
    created_at timestamptz not null default now(),
    unique (document_id, chunk_index),
    unique (document_id, content_hash)
);

create table if not exists rag_chunk_terms (
    chunk_id uuid not null references rag_chunks (id) on delete cascade,
    term text not null,
    term_freq integer not null check (term_freq > 0),
    primary key (chunk_id, term)
);

create table if not exists rag_ingestion_runs (
    id uuid primary key default gen_random_uuid(),
    source_type text not null check (source_type in ('resume', 'github')),
    status text not null default 'running'
        check (status in ('running', 'succeeded', 'partial', 'failed')),
    started_at timestamptz not null default now(),
    finished_at timestamptz,
    documents_seen integer not null default 0,
    documents_indexed integer not null default 0,
    documents_skipped integer not null default 0,
    chunks_indexed integer not null default 0,
    errors jsonb not null default '[]'::jsonb,
    metadata jsonb not null default '{}'::jsonb
);

-- Retrieval audit records intentionally omit the raw query. Only a hash and
-- operational counters are kept so eval and latency work can be reproduced
-- without storing visitor text.
create table if not exists rag_query_runs (
    id uuid primary key default gen_random_uuid(),
    query_hash text not null,
    filters jsonb not null default '{}'::jsonb,
    retrieval_mode text not null,
    rerank_mode text not null,
    dense_hits integer not null default 0,
    lexical_hits integer not null default 0,
    fused_hits integer not null default 0,
    citations integer not null default 0,
    abstained boolean not null default false,
    latency_ms integer not null,
    created_at timestamptz not null default now()
);

create index if not exists rag_documents_source_idx on rag_documents (source_id);
create index if not exists rag_chunks_document_idx on rag_chunks (document_id);
create index if not exists rag_chunks_kind_idx on rag_chunks (kind);
create index if not exists rag_chunks_metadata_idx on rag_chunks using gin (metadata jsonb_path_ops);
create index if not exists rag_chunks_tsv_idx on rag_chunks using gin (tsv);
create index if not exists rag_chunks_embedding_idx
    on rag_chunks using hnsw (embedding vector_cosine_ops);
create index if not exists rag_chunk_terms_term_idx on rag_chunk_terms (term);
create index if not exists rag_ingestion_runs_started_idx
    on rag_ingestion_runs (started_at desc);
create index if not exists rag_query_runs_created_idx on rag_query_runs (created_at desc);
