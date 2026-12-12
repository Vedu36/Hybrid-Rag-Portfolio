# Roadmap

> **Status:** Portfolio phases 1-5 are implemented and covered by automated
> tests. Phase 5 deployment documentation exists but has not been verified
> against live Vercel, Supabase, Upstash, or Groq accounts.
>
> **OpenMCP is discontinued.** The earlier MCP platform plan is archived in
> [`docs/archive/openmcp-roadmap.md`](docs/archive/openmcp-roadmap.md). Do not
> start it without a new, explicit decision.

## Phase summary

| Phase | Focus | Status |
| --- | --- | --- |
| 1 | Next.js/FastAPI split and server-only AI boundary | **Complete** (ADR 0001) |
| 2 | Hybrid RAG with verified citations | **Complete** (ADR 0002) |
| 3 | LLM gateway, routing, versioned cache, and freshness | **Complete** (ADR 0003) |
| 4 | LangGraph agent, signed sessions, durable memory, HITL | **Complete** (ADR 0004) |
| 5 | Real-time AI operations, evaluation, security, and deployment docs | **Implemented; deployment verification pending** |

Phases are ordered so the trust boundary and grounding mature before autonomy,
and observability and evaluation mature before any deployment claim.

## Phase 1 — Server boundary

**Goal:** Keep AI credentials and provider calls out of the browser.

- Next.js owns the site, SEO, GitHub content, resume PDF, and admin session.
- FastAPI owns AI concerns behind a service token.
- Provider failures surface explicitly; there is no canned fallback.

## Phase 2 — Hybrid RAG

**Goal:** Ground answers in the portfolio corpus with verifiable evidence.

- FastEmbed dense retrieval (`BAAI/bge-small-en-v1.5`) plus PostgreSQL BM25,
  fused with Reciprocal Rank Fusion.
- Citation verification against retrieved chunks and deterministic abstention.
- Optional query rewriting, listwise reranking, and faithfulness judging with
  deterministic fallbacks.

## Phase 3 — LLM gateway

**Goal:** Make provider use measurable and resilient.

- Complexity routing between fast and strong models.
- Retries with jitter, circuit breakers, and token budgets.
- Exact, retrieval, and conservative semantic cache tiers with explicit
  invalidation.
- One measured cache benchmark with raw results; no model-quality claim.

## Phase 4 — Agent

**Goal:** Add bounded autonomy without losing control.

- Deterministic classify → tools → answer graph over read-only tools.
- Signed session cookie; no caller-supplied identity.
- Durable Postgres memory, separate from graph checkpoints.
- Human-in-the-loop approval for delete/purge, re-checked on resume.

## Phase 5 — Real-time operations and production readiness

**Goal:** Make the AI service observable while it runs, measure quality
reproducibly, and deploy it safely.

**Deliverables**

- Request-by-request execution traces for retrieval, reranking, cache, memory,
  model calls, agent routing, tool execution, retries, fallbacks, and approvals.
- Live event streaming to the admin console (SSE by default, optional external
  event streaming) with a bounded local trace store.
- Token usage, latency, cost (only when rates are configured), errors, retries,
  fallback, and cache hit/miss/invalidation visibility.
- Optional Langfuse export with redaction; local development works without a
  Langfuse deployment or network access.
- Versioned prompt registry, versioned evaluation datasets, custom evaluation,
  regression thresholds, feedback collection, and run comparisons.
- Security hardening: admin authentication, API-key handling, rate limiting,
  input validation, prompt-injection signals, and error monitoring.
- Deployment documentation for Vercel, Supabase, Upstash, and Groq, plus
  migrations and an environment-variable reference.
- End-to-end verification with tests; no fabricated metrics.

**Acceptance criteria**

- A completed request can be reconstructed from its trace without exposing
  secrets, request bodies, or full retrieved payloads.
- The operations console shows live events and survives a page reload by reading
  the bounded trace history.
- Disabling Langfuse and external caches leaves local development functional.
- Evaluation runs are reproducible from a committed dataset and report raw
  per-case results and thresholds.
- Public and admin surfaces are rate limited and validated; denied operations
  are observable.
- Deployment steps are documented with exact commands and known limitations.

**Non-goals:** Paid hosted observability, always-on telemetry, user tracking,
fabricated benchmark scores, or a claim of production readiness without
evidence.

**Implementation status (2026-12-12):**

Implemented and covered by automated tests:

- Bounded request traces, redaction, `X-Trace-Id`, ops summary/history, and the
  SSE live feed (ADR 0005).
- Admin live operations console with request timelines, cache/retrieval events,
  tool/approval events, errors, latency percentiles, and Langfuse status.
- Optional Langfuse sanitized-span export; local operation does not require it.
- Append-only prompt registry (`PROMPT_VERSION`) reflected in chat metadata,
  traces, and RAG answer-cache keys.
- Versioned evaluation dataset with explicit targets, measured-only pass/fail,
  and a regression comparison command.
- Feedback store (Postgres or bounded memory), API, migration, assistant
  controls, and admin aggregates.
- Distributed Upstash rate limiting with an in-process fallback, admin session
  auth, input validation, and categorical prompt-injection signals.
- Deployment/environment documentation for Vercel, Supabase, Upstash, and Groq.

Not yet demonstrated:

- No live deployment was performed from this repository, so acceptance criteria
  that require a deployed environment remain unverified.
- Supabase Realtime is not implemented; SSE is the selected transport, and the
  per-process limitation is recorded in ADR 0005.
- RAGAS is not a dependency. The committed custom evaluation and regression
  comparison are the implemented evaluation path.

**Next steps (not started):**

- Exercise the deployment guide against real accounts and record evidence.
- Decide whether evaluation thresholds become mandatory CI gates.
- Decide whether traces need a shared store for multi-replica deployments.
