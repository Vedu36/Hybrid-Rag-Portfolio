# ADR 0004: LangGraph agent orchestration with isolated sessions and durable memory

- **Status:** Accepted
- **Date:** 2026-12-11
- **Decision owner:** Portfolio maintainer
- **Scope:** `backend/` (FastAPI), `backend/migrations/`

## Context

ADR 0001–0003 produced a grounded, cached, streaming assistant. Every request is
still one deterministic pipeline: classify nothing, retrieve, generate. That is
the right default for a portfolio Q&A surface, but it cannot:

1. Route different question shapes (portfolio facts, project deep-dives,
   technical explanations) through different retrieval and prompt strategies.
2. Remember a visitor across turns in a way that survives a process restart,
   without mixing that knowledge into the transient conversation buffer.
3. Pause before a destructive operation and wait for an explicit human decision.
4. Let an operator reason about what the agent did, with per-session ownership
   and an audit trail.

The OpenMCP contract still applies: local-first, free to run, deny by default,
validate at the boundary, treat tool output as untrusted, and keep the local
loop fast. `/v1/chat` is a working surface and must not regress.

## Options considered

### A. One free-form tool-calling loop

- Pros: flexible; the model decides when to stop.
- Cons: unbounded cost per turn, unpredictable tool use, hard to test, and it
  moves authorization decisions into model output. Rejected for a public
  portfolio.

### B. Deterministic classifier + specialist routes on a graph runtime

- Pros: cheap local classification, bounded tool calls, explicit edges, each
  node independently testable, and the model is used only to write the answer.
- Cons: rule maintenance, and unusual phrasing falls back to general retrieval.
  Accepted.

### C. Store memory inside graph checkpoints

- Pros: one store.
- Cons: deleting a memory item would be undone by checkpoint replay; retention
  and inspection semantics differ; checkpoint schemas are runtime-owned.
  Rejected. Checkpoints and user memory are separate stores.

### D. Trust client-supplied `user_id` / `session_id`

- Cons: trivial cross-session access. Rejected. Identity is minted and verified
  server-side.

## Decision

### 1. Graph (`backend/src/portfolio_ai/agent/`)

`classify → {memory | sensitive | tools} → answer`, with `memory` and
`sensitive` terminal. Classification is deterministic and local
(`classifier.py`); `router.py` maps intent to a route. `answer` streams through
the existing `LlmGateway`, so routing, retries, budgets, and caching still apply.

| Intent | Route | Read-only tools |
| --- | --- | --- |
| `portfolio_knowledge` | `portfolio` | content catalog, RAG search |
| `project_explanation` | `project` | project lookup, RAG search |
| `technical_question` / `unclear` | `technical` / `answer` | RAG search |
| `memory_update` | `memory` | none; deterministic extraction |
| `memory_query` | `memory` | none; vector recall |
| `memory_delete` / `sensitive_operation` | `sensitive` | none; HITL gate |

Nodes never touch the filesystem, Git, or the database directly. Tools wrap
existing services (`ContentStore`, `RagService`) and are read-only by default;
the executor refuses anything not marked read-only, caps calls per turn, applies
a timeout, and truncates output.

### 2. Identity and isolation

- `POST /v1/agent/session` mints an HMAC-SHA256 signed value in an `HttpOnly`,
  `SameSite=Lax` cookie (`Secure` via `AGENT_COOKIE_SECURE`). A bearer token
  carrying the same signed value is also accepted.
- No route reads `session_id` or `user_id` from a request body. Chat and resume
  derive the principal from the verified cookie only.
- A checkpoint thread is `"{session_id}:{conversation_id}"`. Resume verifies the
  thread prefix **and** the checkpoint's stored `session_id` before continuing;
  a mismatch is `403`.
- Memory rows carry `session_id`; every read, update, and delete is scoped to the
  verified session. Cross-session IDs behave as "not found".
- Agents stay disabled (503) unless `AGENT_SESSION_SECRET` is at least 32
  characters.

### 3. Checkpoints

`AsyncSqliteSaver` (with `aiosqlite`) is the local default at
`AGENT_CHECKPOINT_PATH`. `AGENT_CHECKPOINT_BACKEND=postgres` lazily imports
`AsyncPostgresSaver`, so production can move without touching graph code; a
missing package or DSN raises a configuration error instead of silently falling
back. Checkpoints store workflow state only and are bounded
(`MAX_STATE_MESSAGES = 24`).

### 4. Memory tiers

| Tier | Store | Lifetime | Purpose |
| --- | --- | --- | --- |
| Working | graph checkpoint | per conversation | messages, route, tool results, approvals |
| Prompt window | in-process trim | per turn | token-budgeted history and tool context |
| Episodic | Postgres `agent_memory_items` (`tier='episodic'`) | durable | bounded conversation summaries |
| Semantic / profile | Postgres (`tier='semantic'`) | durable | explicit name, location, preferences, facts |

Durable memory lives in the same Postgres database as RAG (migration
`0002_agent_memory.sql`), reusing `RagRepository.pool` and
`RagService.embeddings` (pgvector, 384 dims). It is not put in the answer cache.
Storage policy (`memory.py`) is backend-agnostic and applied by one
`MemoryManager`: identical statements dedup and raise confidence, a
lower-confidence conflict never overwrites, and an equal/higher conflict
archives the old row and links its successor via `supersedes_id`. Extracted
memory accepts only explicit phrasing ("my name is…", "I prefer…", "remember
that…"), so incidental conversation is not stored.

### 5. Human-in-the-loop

`memory_delete` / `memory_purge` call LangGraph `interrupt()` and persist a
pending `Approval`. `POST /v1/agent/resume` accepts `Command(resume=...)` only
when the caller owns the checkpoint and the supplied `approval_id` matches the
interrupted payload; otherwise the request is denied or treated as a denial.
Resumed nodes re-check the recorded approval before acting, so node re-execution
does not repeat a completed deletion. Additive writes (`memory_update`,
explicit HTTP `POST`) are audited but not interrupted, because the request itself
is the authorization.

### 6. API surface

| Method | Path | Auth | Purpose |
| --- | --- | --- | --- |
| `POST` | `/v1/agent/session` | Public | Mint/refresh the signed visitor cookie |
| `POST` | `/v1/agent/chat` | Signed session | SSE turn with `meta`, `route`, `delta`, `approval_request`, `interrupted`, `done` |
| `POST` | `/v1/agent/resume` | Signed session | Approve/deny one interrupted operation |
| `GET`/`POST`/`PATCH`/`DELETE` | `/v1/agent/memory[/{id}]` | Signed session | List, write, update, delete own memory |
| `GET` | `/v1/agent/admin/sessions/{id}/memory` | Service token | Operator inspection |

`AssistantOrchestrator`, `ConversationStore`, and `/v1/chat` are unchanged.

## Consequences

- **Additive complexity.** One more package surface (LangGraph) and a migration.
  `/v1/chat` keeps its existing path, so the risk is bounded to `/v1/agent/*`.
- **Rules can misfire.** Classification is keyword-based; unusual phrasing falls
  back to general retrieval or `unclear`. That changes cost and retrieval style,
  not authorization.
- **SQLite is single-host.** The default checkpointer is for local development
  and a single replica. Multi-replica deployments must use the Postgres backend
  and a shared database.
- **Memory is visitor-scoped, not account-scoped.** A visitor who loses the
  cookie loses access to that memory; there is no account recovery, by design.
- **Deletion is tombstone-based.** `forget` marks a row deleted and audits the
  outcome; it does not guarantee physical erasure. A retention job is future
  work.
- **Prompt injection is contained, not eliminated.** Retrieved documents are
  fenced as untrusted context and cannot change routes or authorization, but the
  model can still repeat malicious text.
- **No production benchmark yet.** This ADR reports tests only, not latency,
  cost, or task-success measurements.

## Verification status (2026-12-11)

Environment: Windows, Python 3.12, project `backend/` virtual environment
created by `uv`. Commands run from `backend/`:

```sh
uv run ruff check .          # All checks passed
uv run ruff format --check . # 87 files already formatted
uv run mypy src              # Success: no issues found in 57 source files
uv run pytest                # 183 passed, 2 skipped (Postgres integration, opt-in)
```

The skipped tests are the existing Postgres integration suite, gated on
`RAG_TEST_DATABASE_URL`. Agent coverage is deterministic and uses in-memory
`MemoryStore` and `InMemorySaver` doubles; it does not call a model provider or
the Supabase database. The SQLite checkpointer test opens a real temporary
database. No latency, token, cost, or success-rate metric is claimed here.

## Revisit when

- Rule-based classification produces a measurable misclassification rate; then
  evaluate a small local classifier with a labeled set.
- Multi-replica deployment begins; move checkpoints to Postgres and add shared
  memory/retention jobs.
- Retention or privacy requirements demand physical erasure instead of
  tombstones.
- Tool set grows beyond read-only retrieval; write/execute tools require a new
  design review with explicit capability policy.
- Agent quality needs measurement; add a task-success evaluation with raw
  artifacts before publishing any number.
