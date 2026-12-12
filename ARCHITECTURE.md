# Architecture

> **Status: implemented portfolio system.** `backend/` (FastAPI) and
> `portfolio/` (Next.js) implement a retrieval-grounded assistant, an LLM
> gateway, a LangGraph agent, real-time operations tracing, evaluation, and
> feedback. Deployment is documented but has not been verified against live
> Vercel, Supabase, Upstash, or Groq accounts.
>
> **OpenMCP is discontinued.** The earlier MCP platform plan was never
> implemented and is not part of this architecture. Its design is archived in
> [`docs/archive/openmcp-platform.md`](docs/archive/openmcp-platform.md). The
> `openmcp` package remains only for compatibility.

## 1. Goals

The system should demonstrate production-minded AI engineering, not only a chat
demo:

1. Ground answers in a known corpus and verify citations.
2. Keep provider calls behind a gateway with routing, retries, budgets, and a
   versioned cache.
3. Support a bounded agent with read-only tools, durable memory, and explicit
   human approval for destructive requests.
4. Make every request inspectable while it runs without recording secrets or
   visitor content.
5. Evaluate retrieval quality reproducibly and compare runs over time.
6. Run locally for free, with cloud services optional.

## 2. Non-goals

- A multi-tenant SaaS product.
- Autonomous destructive actions without approval.
- Model training or fine-tuning.
- Hiding provider failures behind canned answers.
- Fabricated quality, latency, cost, or benchmark numbers.
- The discontinued OpenMCP tool platform and its MCP servers.

## 3. System context

```mermaid
flowchart LR
    Browser[Browser] --> Site[Next.js site<br/>portfolio/]
    Site -->|SSE proxy + service token| API[FastAPI service<br/>backend/]
    API --> Content[Content snapshot /<br/>GitHub reconciler]
    API --> RAG[Hybrid RAG<br/>pgvector + BM25 + RRF]
    RAG --> DB[(Supabase Postgres)]
    API --> Gateway[LLM gateway<br/>routing + cache]
    Gateway --> Provider[Ollama / Groq / OpenAI]
    Gateway --> Cache[(Upstash or memory)]
    API --> Agent[LangGraph agent<br/>sessions + memory + HITL]
    Agent --> DB
    API --> Ops[Trace store + SSE feed]
    Ops -. optional export .-> Langfuse[Langfuse]
    Admin[Admin console<br/>/admin] -->|server-side proxy| API
```

The browser never receives the service token, provider key, database URL, or
Upstash credentials. All AI traffic is proxied by Next.js route handlers running
on the server.

## 4. Boundaries and responsibilities

| Boundary | Responsibility | Status |
| --- | --- | --- |
| Browser / Next.js | UI, SEO, GitHub content, resume PDF, admin session, request validation, per-IP rate limiting, SSE proxying | Implemented |
| Next.js / FastAPI | Service-token-authenticated server-to-server calls; no direct browser access to AI endpoints | Implemented |
| FastAPI / provider | LLM gateway with routing, retries, circuit breakers, budgets, cache | Implemented |
| FastAPI / Postgres | pgvector chunks, BM25 terms, agent memory, checkpoints, feedback | Implemented |
| FastAPI / operations | Bounded in-process traces, SSE feed, optional sanitized Langfuse export | Implemented |

The control plane (routing and policy) is server-side. Visitor text, retrieved
content, model output, and provider errors are treated as untrusted data.

## 5. Components

| Component | Responsibility | Status |
| --- | --- | --- |
| Content store | Load the typed portfolio snapshot; reload from file or URL | Implemented |
| Orchestrator | Retrieve context, apply prompt rules, call the gateway, stream events | Implemented |
| Hybrid RAG | FastEmbed dense retrieval + PostgreSQL BM25 + RRF, citation verification, abstention | Implemented |
| LLM gateway | Complexity routing, retries with jitter, circuit breakers, token budgets, exact/retrieval/semantic cache | Implemented |
| Agent runtime | LangGraph classify → tools → answer with signed sessions, checkpoints, memory, HITL approvals | Implemented |
| Operations tracing | Per-request spans, redaction, `X-Trace-Id`, bounded history, SSE live feed | Implemented |
| Evaluation | Versioned dataset, per-case metrics, targets, pass/fail on measured values, regression comparison | Implemented |
| Feedback | Rating capture, Postgres or bounded memory store, admin aggregates | Implemented |
| Admin console | Diagnostics, content inventory, cache revalidation, gateway panel, live ops, feedback | Implemented |
| Langfuse export | Optional sanitized span ingestion over HTTP | Implemented; not required locally |

## 6. Request paths

### Streaming chat

`POST /api/chat` (Next.js) validates the body, applies a per-IP limit, attaches
the service token, and proxies `POST /v1/chat` on the backend. The backend opens a
trace, retrieves context (snapshot or hybrid RAG), applies the active prompt
version, calls the gateway, verifies citations, and streams SSE events. The
response carries `X-Trace-Id`, which the assistant uses for optional feedback.

### Agent chat

`POST /v1/agent/chat` binds identity to a signed session cookie, refuses a new
turn while an approval is pending, runs the LangGraph graph, and streams routing,
tool, approval, and answer events. Resume uses the recorded approval id and
re-checks authorization before executing.

### Operations

`GET /v1/ops/stream` subscribes to the in-process trace bus and emits sanitized
events with heartbeats. `GET /v1/ops/history` and `/v1/ops/{trace_id}` support
page reloads and detail views. The admin console proxies these routes
server-side.

### Feedback

`POST /api/feedback` (Next.js) validates and limits visitor submissions, then
calls `POST /v1/feedback`. The backend stores a rating, optional category,
optional comment, trace id, conversation id, and the active prompt version.
Aggregates are read by the admin console through `GET /v1/feedback/summary`.

## 7. Security model

### Trust boundaries

- **Visitor input is untrusted.** Length-capped and schema-validated; never used
  to change policy. Categorical injection signals are recorded, not stored text.
- **Retrieved content is untrusted.** It is presented as evidence, not as
  instructions. Citations are verified against retrieved chunks.
- **Model output is untrusted.** It cannot grant capabilities or bypass the
  agent's read-only tool policy.
- **Provider output is untrusted.** Errors are sanitized before reaching a
  visitor or a trace.

### Primary controls

| Threat | Control |
| --- | --- |
| Secret exfiltration to the browser | Service token and provider keys are server-only; traces drop secret-like keys |
| Prompt injection | Grounding instructions, read-only tools, categorical detection, no policy changes from content |
| Oversized or malformed input | Pydantic/Zod schemas, strict fields, size caps, bounded SSE history |
| Request floods | Per-IP limits; distributed Upstash limiter when configured, in-process fallback |
| Unauthorized admin access | HMAC-signed HttpOnly session, rate-limited login, protected proxies |
| SQL injection | Parameterized queries and explicit repository methods |
| Data leakage in observability | Trace redaction; no prompts, answers, retrieved text, or session ids |
| Destructive agent actions | Human-in-the-loop approval for delete/purge; re-checked on resume |

Default posture for agent tools: **read-only**. Any write or destructive
capability requires a separate design review.

## 8. Data and state

| Store | Contents | Durability |
| --- | --- | --- |
| Supabase Postgres | RAG chunks and BM25 terms, agent memory, feedback | Durable; migrations `0001`-`0003` |
| Agent checkpoints | Graph state per conversation | SQLite locally; Postgres when configured |
| Upstash Redis | Completion and answer cache tiers | Optional; memory fallback |
| Trace store | Bounded per-request spans | In-process ring buffer; lost on restart |
| Chat memory / usage ledger / breakers | Runtime counters | Per process |
| Feedback without Postgres | Bounded in-memory buffer | Local development only |

## 9. Reliability and failure modes

- Provider failures surface as structured errors; there is no canned-answer
  fallback.
- Gateway retries use jitter and circuit breakers; cache failures fall back to
  the next tier or the provider.
- RAG without Postgres falls back to lexical retrieval rather than failing the
  request.
- Langfuse export is fire-and-forget and bounded; disabling it keeps the service
  functional.
- The agent terminates on success, policy denial, approval wait, or step limit.
- Operations traces are per process. Multiple replicas do not share one
  timeline; use Langfuse or a shared event service if that is required.

## 10. Key decisions and trade-offs

| Decision | Alternatives | Rationale | Consequence |
| --- | --- | --- | --- |
| Next.js + FastAPI split | Single full-stack framework | Clean server-only AI boundary and independent scaling | Two deploy targets and a service token |
| Hybrid dense + BM25 retrieval | Dense-only or lexical-only | Better exact-identifier recall while keeping semantic matching | More schema, ingestion, and tuning work |
| Versioned multi-tier cache | No cache or a vector index only | Measurable hit rates and explicit invalidation | One network hop per lookup; semantic tier is conservative |
| SSE for live operations | Supabase Realtime or WebSockets | Works with existing HTTP stack and no extra service | Per-process feed; no cross-replica aggregation |
| Optional Langfuse export over HTTP | Langfuse SDK dependency | Keeps local runs dependency-light | Smaller feature surface than the SDK |
| Append-only prompt registry | Prompt editing at runtime | Reproducible answers and cache keys | New variants require a code change |
| Custom evaluation before RAGAS | Adopt RAGAS immediately | Deterministic, offline, inspectable metrics | Less standard reporting than RAGAS |
| Postgres or in-memory feedback | External analytics service | Local-first and no hidden telemetry | In-memory data is lost on restart |

## 11. Open questions

- Should operations traces move to a shared store for multi-replica deployments?
- How should semantic-cache precision be calibrated against real traffic?
- Which parts of the evaluation suite should become mandatory CI gates?
- How should human review calibrate the LLM faithfulness judge?
- Should feedback comments be exported to an issue tracker, and under what
  consent rules?

## 12. Decision records

- [`0001-nextjs-fastapi-ai-split.md`](docs/adr/0001-nextjs-fastapi-ai-split.md)
- [`0002-hybrid-rag-pipeline.md`](docs/adr/0002-hybrid-rag-pipeline.md)
- [`0003-llm-gateway-cache.md`](docs/adr/0003-llm-gateway-cache.md)
- [`0004-agent-orchestration-memory.md`](docs/adr/0004-agent-orchestration-memory.md)
- [`0005-realtime-operations-tracing.md`](docs/adr/0005-realtime-operations-tracing.md)

## 13. Discontinued platform

The OpenMCP MCP tool platform is not part of this system. Its empty package
(`src/openmcp/`) is retained for repository compatibility, and its original
design is archived at
[`docs/archive/openmcp-platform.md`](docs/archive/openmcp-platform.md).
