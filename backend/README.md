# Portfolio AI backend

FastAPI service that owns every AI concern for the portfolio: portfolio-content
ingestion, retrieval, prompt construction, the LLM gateway, streaming, bounded
conversation memory, caching, diagnostics, retrieval evaluation, an optional
LangGraph agent with per-visitor sessions and durable memory, and a bounded
real-time operations trace of each request.

The Next.js app in `../portfolio` is the only intended client. It proxies chat
over SSE and calls the status, diagnostics, ingestion, and evaluation endpoints
from server-side code. The browser never receives the service token or a
provider API key.

## Run locally

```bash
cd backend
cp .env.example .env
uv sync
uv run uvicorn portfolio_ai.main:app --reload --port 8000
```

Then set `AI_BACKEND_URL=http://127.0.0.1:8000` and a matching `AI_BACKEND_TOKEN`
in `../portfolio/.env.local` (the token goes in `SERVICE_TOKEN` here).

The default content snapshot is `content/portfolio.json`. Regenerate it from the
canonical TypeScript content with `npm run content:export` inside `portfolio/`,
and verify drift with `npm run content:check`.

## Docker

The image installs the locked dependencies, copies the source and content
snapshot, runs as a non-root user, and exposes a `/v1/health` healthcheck.

```bash
docker build -t portfolio-ai .
docker run --rm -p 8000:8000 --env-file .env portfolio-ai
```

`SERVICE_TOKEN` is only optional for local development. Set it in every shared
deployment; the service rejects protected routes without it once configured.

## Endpoints

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| `GET` | `/v1/health` | Public | Service, content, and provider state |
| `GET` | `/v1/status` | Public | Safe provider and content configuration |
| `POST` | `/v1/chat` | Service token | SSE chat with retrieval, memory, and streaming |
| `POST` | `/v1/diagnostics` | Service token | Provider or content probe |
| `GET` | `/v1/content` | Service token | Content summary and project catalog |
| `POST` | `/v1/content/ingest` | Service token | Reload from the configured file or URL |
| `GET` | `/v1/evals/retrieval` | Service token | Deterministic retrieval evaluation |
| `GET` | `/v1/rag/status` | Service token | Hybrid RAG reachability, sources, and runs |
| `POST` | `/v1/rag/ingest` | Service token | Index the resume PDF and/or GitHub repos |
| `POST` | `/v1/rag/search` | Service token | Hybrid retrieval with citations, no generation |
| `POST` | `/v1/rag/chat` | Service token | SSE grounded chat with verified citations |
| `GET` | `/v1/rag/evals` | Service token | Recall@K, MRR, citation accuracy, optional judge |
| `POST` | `/v1/rag/reconcile` | Service token | Background re-read of GitHub; skips unchanged hashes |
| `POST` | `/v1/webhooks/github` | HMAC signature | Incremental reindex on GitHub push/release events |
| `GET` | `/v1/gateway/status` | Service token | Routing, cache, usage, circuits, webhook state |
| `GET` | `/v1/cache/health` | Service token | Backend PING and cache statistics |
| `GET` | `/v1/usage` | Service token | Token usage, budget, avoided tokens/cost |
| `POST` | `/v1/cache/invalidate` | Service token | Delete cached dependencies (`resume`, `github`, repo) |
| `POST` | `/v1/agent/session` | Public | Mint/refresh the signed visitor session cookie |
| `POST` | `/v1/agent/chat` | Signed session | SSE agent turn (routing, tools, memory, HITL) |
| `POST` | `/v1/agent/resume` | Signed session | Approve or deny one interrupted operation |
| `GET`/`POST` | `/v1/agent/memory` | Signed session | List or write the caller's memory |
| `PATCH`/`DELETE` | `/v1/agent/memory/{id}` | Signed session | Update or delete the caller's memory item |
| `GET` | `/v1/agent/admin/sessions/{id}/memory` | Service token | Operator inspection of one session |
| `GET` | `/v1/ops/summary` | Service token | Bounded trace totals, latency percentiles, recent errors |
| `GET` | `/v1/ops/traces` | Service token | Recent request traces (newest first) |
| `GET` | `/v1/ops/traces/{trace_id}` | Service token | One request trace with its sanitized event timeline |
| `GET` | `/v1/ops/stream` | Service token | Live SSE trace feed with heartbeat |
| `POST` | `/v1/feedback` | Service token | Store one visitor rating and optional reason/comment |
| `GET` | `/v1/feedback/summary` | Service token | Aggregate rating, helpful rate, reasons, recent entries |

Chat events are Server-Sent Events with `data: {"type":"..."}` payloads:
`meta`, `delta`, `citations`, `abstained`, `done`, or `error`.

## Hybrid RAG

When `SUPABASE_DB_URL` is set (Postgres 17 + `pgvector`), the assistant
retrieves from an indexed corpus — the resume PDF (`RAG_RESUME_PATH`) and public
GitHub repositories (`RAG_GITHUB_USERNAME`) — instead of the in-process lexical
snapshot. Without it, chat keeps the lexical retriever and the `/v1/rag/*`
endpoints answer with a 503 rather than pretending.

1. Apply the schema: `backend/migrations/0001_rag_schema.sql` (idempotent).
2. Set `SUPABASE_DB_URL` in `backend/.env` (never committed). A Supabase pooler
   URL in transaction mode works; the repository disables prepared statements.
3. Trigger ingestion from the admin console (Integrations → Hybrid RAG) or
   `POST /v1/rag/ingest {"sources":["resume","github"]}`.

Retrieval is dense (local FastEmbed `BAAI/bge-small-en-v1.5`, 384 dims, HNSW)
plus real Okapi BM25 computed from `rag_chunk_terms` with live corpus
statistics, fused by Reciprocal Rank Fusion. Groq is optional and only powers
query rewriting, listwise reranking, and the faithfulness judge; every path has
a deterministic fallback. Answers carry `[n]` citations verified against the
retrieved chunks; uncited answers become an explicit abstention.

Retrieval quality is evaluated against `backend/evals/rag_cases.json`
(document-level Recall@K and MRR). Faithfulness requires the Groq judge and is
always labeled judge-based. Captured runs live in `backend/evals/`.

The dataset carries a `version` and explicit targets. `GET /v1/rag/evals`
reports `passed`, `failedChecks`, and `uncheckedChecks`: a metric is only checked
when it was actually measured, so a retrieval-only run never claims a
faithfulness result. Compare two runs and fail on aggregate regressions with:

```sh
uv run python evals/compare_evals.py baseline.json current.json
```

## LLM gateway, cache, and freshness

The gateway sits between the RAG service and the provider:

- **Routing.** Groq questions are scored for complexity. Narrow lookups use the
  fast model; multi-part, comparative, or design questions use the strong model
  (`GATEWAY_FAST_MODEL` / `GATEWAY_STRONG_MODEL`). Helper calls use
  `GATEWAY_HELPER_MODEL`.
- **Resilience.** Retryable failures back off with full jitter, then fall back
  to the other model. Per-model circuit breakers open after repeated failures.
- **Budgets.** `GATEWAY_DAILY_TOKEN_BUDGET` caps a rolling UTC day. Dollar
  estimates require `GROQ_PRICE_INPUT_PER_MILLION` and
  `GROQ_PRICE_OUTPUT_PER_MILLION`; without them the API reports tokens only.
- **Caching.** Exact answers, semantic answers, retrieval results, completions,
  GitHub tool responses, and query embeddings are cached with TTLs. Keys embed
  a knowledge version; invalidation deletes dependency sets and bumps a
  generation counter, so a partial delete cannot serve a stale answer.
- **Freshness.** `POST /v1/webhooks/github` verifies the HMAC signature, checks
  the configured owner, and reindexes one repository in the background. A
  scheduled reconciliation loop covers missed webhooks
  (`RAG_RECONCILE_INTERVAL_SECONDS`).

`CACHE_BACKEND=auto` uses Upstash Redis REST only when
`UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN` are set, otherwise an
in-process cache. `CACHE_BACKEND=upstash` fails at startup without credentials;
`memory` forces local mode. Set `GITHUB_WEBHOOK_SECRET` to the same value as the
GitHub webhook; the route returns 503 when unset.

Measured cache mechanics and reproduction steps are in
[`docs/adr/0003-llm-gateway-cache.md`](../docs/adr/0003-llm-gateway-cache.md).
The benchmark is `backend/evals/cache_bench.py`; it refuses to run without an
explicit REST endpoint so results are never attributed to the in-memory
fallback.

## Agent orchestration

`/v1/agent/*` is additive; `/v1/chat` is unchanged. It requires
`AGENT_SESSION_SECRET` (32+ characters) or all agent routes return `503`.

- **Routing.** A deterministic local classifier maps a question to a specialist
  route (portfolio, project, technical, memory, sensitive). Only the answer node
  calls a model, through the existing LLM gateway.
- **Tools.** Nodes call read-only tools that wrap `ContentStore` and
  `RagService` (content catalog, project lookup, RAG search). The executor
  refuses non-read-only tools, caps calls per turn, applies a timeout, and
  truncates output. Nodes never touch the filesystem, Git, or the database.
- **Identity.** `POST /v1/agent/session` sets an HMAC-signed, `HttpOnly`,
  `SameSite=Lax` cookie. Chat, resume, and memory derive the session from that
  cookie only; request bodies cannot supply a `session_id` or `user_id`.
  Checkpoints are keyed `"{session_id}:{conversation_id}"`, and resume checks
  ownership before continuing.
- **Checkpoints.** `AsyncSqliteSaver` at `AGENT_CHECKPOINT_PATH` is the local
  default. `AGENT_CHECKPOINT_BACKEND=postgres` uses `langgraph-checkpoint-postgres`
  (install it separately) with `AGENT_CHECKPOINT_DSN` or `SUPABASE_DB_URL`.
- **Memory.** Explicit statements ("my name is…", "I prefer…", "remember
  that…") are extracted deterministically and stored in Postgres (migration
  `0002_agent_memory.sql`) with pgvector, reusing the RAG pool and embeddings.
  Graph checkpoints and user memory are separate stores, so restoring a
  checkpoint cannot resurrect deleted memory.
- **Human-in-the-loop.** Delete/purge requests interrupt and wait for
  `POST /v1/agent/resume` with the matching `approval_id`. Unauthorized or
  mismatched resumes are rejected; a resumed node re-checks the recorded
  approval so re-execution does not repeat a completed delete.

Design, trade-offs, and test evidence: [`docs/adr/0004-agent-orchestration-memory.md`](../docs/adr/0004-agent-orchestration-memory.md).

## Operations and tracing

`OPS_ENABLED=true` (the default) makes every `/v1/*` request except health,
status, and ops routes open a trace. The response carries `X-Trace-Id`.

- **Timeline.** Retrieval mode and hit count, rerank mode, completion cache
  tier, lexical retrieval cache hits/misses, model, task, complexity, prompt and
  completion tokens, latency, attempts, fallback use, agent route, tool
  name/status/latency, approval requests, citation counts, abstentions, prompt
  version, and errors.
- **Prompt-injection signals.** Chat and agent turns record a categorical
  `security.input` event when visitor text looks like an instruction override,
  prompt exfiltration, or role hijack. The request is not blocked, and the text
  itself is never stored.
- **Redaction.** The trace store drops keys that look like secrets or content
  (prompts, messages, answers, retrieved text, session ids) and refuses nested
  objects. Text deltas are never recorded.
- **History.** `OPS_TRACE_CAPACITY` bounds how many recent traces are kept
  (`/v1/ops/traces`). Older traces are evicted; this is a debugging buffer, not
  durable storage.
- **Live feed.** `/v1/ops/stream` sends one `summary` event on connect, then
  `trace-event` and `trace-end` events, with a comment heartbeat. The Next.js
  admin console proxies it; the browser never holds the service token.
- **Langfuse (optional).** Set `LANGFUSE_HOST`, `LANGFUSE_PUBLIC_KEY`, and
  `LANGFUSE_SECRET_KEY` to export sanitized spans to the Langfuse ingestion API.
  Export is asynchronous and best-effort; failed batches are dropped and counted
  in `/v1/ops/summary`. Unset keys leave local development fully functional.
- **Scope.** Traces and subscriptions are per process. Multiple replicas each
  have their own bounded history; use Langfuse or a shared event service when a
  single global timeline is required.

Design and trade-offs: [`docs/adr/0005-realtime-operations-tracing.md`](../docs/adr/0005-realtime-operations-tracing.md).

## Prompt versioning and feedback

- **Prompt variants.** Lexical and RAG rules are registered by version in
  `prompt.py` and `rag/prompt.py`. `PROMPT_VERSION` selects one; an unknown value
  fails at startup. The active version appears in chat `meta` and trace
  retrieval events, and RAG answer-cache keys include it so variants cannot share
  a cached answer.
- **Feedback.** `POST /v1/feedback` accepts a rating from 1 to 5 with an optional
  category, comment, trace id, and conversation id. With `SUPABASE_DB_URL` set,
  entries are stored in Postgres (migration `0003_feedback.sql`); otherwise a
  bounded in-memory buffer is used. Comments are whitespace-normalized,
  length-capped, treated as untrusted text, and never logged.
- **Aggregates.** `GET /v1/feedback/summary` reports total responses, average
  rating, helpful rate, reason counts, prompt-version counts, and recent entries.
  The admin operations console renders the same summary.

## Verify

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
uv run mypy src
```

Tests are deterministic and do not require a model provider or a database.
Provider streaming is tested with `httpx.MockTransport`; the live provider path
is verified by the deployment probe.

Postgres integration tests are opt-in and run against a local pgvector
container:

```bash
docker run --name portfolio-rag-pg -e POSTGRES_PASSWORD=postgres -e POSTGRES_DB=portfolio -p 55432:5432 pgvector/pgvector:pg17
RAG_TEST_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:55432/portfolio uv run pytest tests/test_rag_integration.py tests/test_feedback_integration.py
```

`test_feedback_integration.py` creates only the `feedback` table and cleans up
its own marker rows, so it does not require the full RAG schema.

## Boundaries

- The `/v1/chat` assistant is tool-free. It retrieves from the portfolio
  snapshot only. `/v1/agent/*` may call read-only retrieval tools.
- `/v1/chat` conversation memory is in-memory, bounded, and expires. It is not
  persisted. `/v1/agent/*` memory and checkpoints are persisted separately.
- The default agent checkpointer is SQLite and single-host; use the Postgres
  backend for multiple replicas.
- `forget` tombstones a memory row and audits the outcome. Physical retention
  jobs are not implemented.
- Cache state is shared only when Upstash is configured. The in-memory fallback
  is per process; multi-instance deployments need a shared backend for
  invalidation across instances. Budgets and circuit state are always per
  process.
- Semantic cache hits are conservative (`CACHE_SEMANTIC_THRESHOLD`, default
  0.93) and are re-verified against their stored citations before use.
- Operations traces and live subscriptions are per process and bounded. They are
  not durable and do not include prompts, answers, or retrieved text.
- `POST /v1/content/ingest` can only reload the configured file or the configured
  `CONTENT_SOURCE_URL`; it cannot fetch arbitrary URLs.
