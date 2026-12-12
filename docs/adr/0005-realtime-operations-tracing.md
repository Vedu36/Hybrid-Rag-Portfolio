# ADR 0005: Real-time operations via a bounded trace store and SSE

- **Status:** Accepted
- **Date:** 2026-12-12
- **Scope:** Portfolio demo (`backend/`, `portfolio/`), Phase 5.

## Context

Phase 5 requires operators to watch AI work while it happens: retrieval,
reranking, cache behaviour, model calls, retries, fallbacks, agent routing, tool
execution, approvals, errors, and latency. The portfolio is local-first, runs
without paid services, and already streams assistant output over SSE. The
operations console sits behind an authenticated Next.js admin session and talks
to the FastAPI service with a server-only service token.

The system must not persist prompts, answers, retrieved text, or secrets in
traces, and local development must work with no external observability service.

## Options considered

1. **Require Supabase Realtime or another hosted event service.** Strong
   multi-instance fan-out and retention, but adds a mandatory cloud dependency,
   credentials, and a second auth model for a demo that mostly runs as one
   service process.
2. **Require self-hosted or cloud Langfuse for all tracing.** Good trace UI and
   evaluation integration, but local development would depend on another
   service, and the admin console would not control its own redaction boundary.
3. **In-process bounded trace store plus SSE, with optional Langfuse export.**
   Keeps the default path free and offline, reuses the existing SSE pattern and
   admin proxy, and lets Langfuse be enabled deliberately. Trace history is
   per process and bounded.
4. **Log-only observability.** Simple, but cannot reconstruct a request or feed a
   live timeline without log scraping.

## Decision

Adopt option 3.

- A pure ASGI middleware opens one trace per API request and returns
  `X-Trace-Id`. The store is a fixed-size ring buffer; older traces are evicted.
- A sanitizer runs at the store boundary. Sensitive keys, prompts, messages,
  answers, retrieved content, and non-scalar objects are dropped; strings are
  truncated. Callers still pass only explicit, small attributes.
- `GET /v1/ops/stream` serves live events over SSE and `GET /v1/ops/traces`
  serves bounded history, so the admin console survives a page reload.
- The optional Langfuse exporter subscribes to the same events and batches them
  over the public ingestion API with redacted metadata. It never runs on the
  request path and is disabled unless a host and both keys are configured.
- Service-token protection stays in FastAPI; the Next.js admin cookie stays in
  Next.js. The browser never receives the service token.
- A failure to record or export a trace must never fail a user request.

## Consequences

- Trace history and live fan-out are per process. Multiple replicas produce
  separate histories; a shared event service is required for global timelines.
  This is recorded as a known limitation rather than hidden.
- The in-process buffer favours recent debugging over retention. The ring size is
  configurable (`OPS_TRACE_CAPACITY`).
- Langfuse export is best-effort: failed batches are dropped and counted, not
  retried indefinitely, so a Langfuse outage cannot exhaust memory.
- SSE needs a long-lived connection. The Next.js proxy must not buffer, and some
  serverless hosts cap stream duration; the deployment guide documents this.
- No prompt or answer content is available in traces. Debugging a specific answer
  still requires application logs or Langfuse payloads, which are intentionally
  not captured.

## Revisit when

- More than one backend replica must share a live timeline, or traces must
  survive a restart.
- Trace volume or retention needs exceed a bounded in-process buffer.
- A hosted event service is approved as a required deployment dependency.
- The redaction policy needs to store reviewed, explicitly allowlisted snippets
  for debugging.
