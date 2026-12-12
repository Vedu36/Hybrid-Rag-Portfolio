-- Visitor feedback. Apply with:
--   psql "$SUPABASE_DB_URL" -f backend/migrations/0003_feedback.sql
--
-- Feedback is intentionally decoupled from traces: trace rows are a bounded
-- in-process buffer, while this table keeps aggregate quality signals. Comments
-- are visitor text, stored as untrusted data and never written to application
-- logs or observability traces.

create table if not exists feedback (
    id uuid primary key,
    created_at timestamptz not null default now(),
    rating smallint not null check (rating between 1 and 5),
    helpful boolean not null,
    reason text check (reason in ('inaccurate', 'slow', 'unhelpful', 'other')),
    comment text check (comment is null or char_length(comment) <= 500),
    trace_id text check (trace_id is null or trace_id ~ '^[0-9a-f]{32}$'),
    conversation_id text check (
        conversation_id is null or char_length(conversation_id) <= 64
    ),
    prompt_version text not null default 'v1'
);

create index if not exists feedback_created_at_idx
    on feedback (created_at desc);

create index if not exists feedback_prompt_version_idx
    on feedback (prompt_version, created_at desc);
