# Roadmap

> **Status:** Phase 0 is complete for the OpenMCP platform. Platform phases 1-9
> are planned and have not been implemented. The separate portfolio demo track
> (`backend/` + `portfolio/`) has completed phases 1-4 and is in phase 5. Do not
> start a platform phase without explicit approval.

## Phase summary

| Phase | Focus | Status |
| --- | --- | --- |
| 0 | Engineering foundation and agentic coding environment | **Complete** |
| 1 | MCP tool contract and read-only filesystem server | Planned |
| 2 | Git inspection server | Planned |
| 3 | Policy-enforced terminal server | Planned |
| 4 | Read-only database server | Planned |
| 5 | Tool registry and discovery | Planned |
| 6 | LangGraph orchestration with Ollama | Planned |
| 7 | Observability with Langfuse | Planned |
| 8 | Evaluation harness and benchmarks | Planned |
| 9 | Hardening, packaging, and release | Planned |

Phases are ordered so that security and contracts mature before autonomy grows.

## Portfolio demo track

The AI engineer portfolio in `backend/` and `portfolio/` is a separate
demonstration product. It has its own phases and decision records; it does not
implement or satisfy the OpenMCP platform phases above.

| Phase | Focus | Status |
| --- | --- | --- |
| 1 | Next.js/FastAPI split and server-only AI boundary | **Complete** (ADR 0001) |
| 2 | Hybrid RAG with verified citations | **Complete** (ADR 0002) |
| 3 | LLM gateway, routing, versioned cache, and freshness | **Complete** (ADR 0003) |
| 4 | LangGraph agent, signed sessions, durable memory, HITL | **Complete** (ADR 0004) |
| 5 | Real-time AI operations, evaluation, security, and production deployment | **In progress** |

### Portfolio Phase 5 — Real-time AI operations and production readiness

**Goal:** Make the portfolio AI service observable while it runs, measure its
quality reproducibly, and deploy it safely.

**Deliverables**

- Request-by-request execution traces for retrieval, reranking, cache, memory,
  model calls, agent routing, tool execution, retries, fallbacks, and approvals.
- Live event streaming to the admin console (SSE by default, optional external
  event streaming) with a bounded local trace store.
- Token usage, latency, cost (only when rates are configured), errors, retries,
  fallback, and cache hit/miss/invalidation visibility.
- Optional Langfuse export with redaction; local development must work without
  a Langfuse deployment or network access.
- Versioned prompt registry, versioned evaluation datasets, RAGAS/custom
  evaluation, regression thresholds, feedback collection, and run comparisons.
- Security hardening: admin authentication, API-key handling, rate limiting,
  input validation, prompt-injection containment, and error monitoring.
- Production deployment documentation for Vercel, Supabase, Upstash, and Groq,
  plus database migrations and environment-variable reference.
- End-to-end verification with tests and recorded evidence; no fabricated
  metrics.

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
- Deployment steps work from a clean checkout and are documented with the exact
  commands and known limitations.

**Non-goals:** Paid hosted observability, always-on telemetry, user tracking,
fabricated benchmark scores, or a claim of production readiness without
evidence.


## Phase 0 — Engineering foundation

**Goal:** Establish a reproducible repository and agentic coding environment.

**Delivered**

- Apache-2.0 license, README, architecture, roadmap, metrics, and evaluation
  documents.
- `AGENTS.md` operating contract.
- Python package skeleton with uv, Ruff, pytest, and mypy configuration.
- OpenCode skills for agentic coding and AI system design.
- Read-only `architect` and `reviewer` subagents.
- `/plan-task`, `/verify`, and `/review` commands.
- Project-level OpenCode policy for external access and `.env` edits.
- `.gitignore` and `.env.example` with no secrets.

**Acceptance criteria**

- `uv sync` succeeds and produces a lockfile.
- `uv run ruff check .` passes.
- `uv run ruff format --check .` passes.
- `uv run pytest` passes.
- `uv run mypy src` passes.
- OpenCode resources are in the supported project-level locations.
- Documentation distinguishes implemented from planned functionality.

**Verification evidence (2026-11-24, local, not CI)**

Environment: Windows 11 (10.0.26300), uv 0.13.9, uv-managed CPython 3.12.16.

| Command | Result |
| --- | --- |
| `uv sync` | Succeeded; resolved and installed 14 packages; built `openmcp` 0.1.0 |
| `uv lock --check` | Resolved 14 packages; lockfile current |
| `uv run ruff check .` | All checks passed |
| `uv run ruff format --check .` | 17 files already formatted |
| `uv run pytest` | 1 passed |
| `uv run mypy src` | Success: no issues found in 1 source file |
| `python -m json.tool .opencode/opencode.json` | Valid JSON |
| OpenCode resource check | Skills, agents, commands, pyproject, license, and required paths validated |

**Non-goals:** MCP tools, orchestration, LLM calls, observability, benchmarks.

## Phase 1 — MCP tool contract and read-only filesystem server

**Goal:** Prove the tool plane with a narrow, safe capability.

**Deliverables**

- Shared MCP tool contract and schema validation utilities.
- Read-only filesystem operations: list, stat, read, and search within
  configured roots.
- Path confinement, size limits, encoding checks, and structured errors.
- Contract tests for schema conformance and denial cases.

**Acceptance criteria**

- Traversal, symlink escape, and out-of-root access are rejected by tests.
- Malformed inputs produce structured errors, not tracebacks.
- Every tool declares risk level, timeout, and output limits.
- No write operation is exposed.

**Non-goals:** File writes, deletion, recursive unrestricted search, Git access.

## Phase 2 — Git inspection server

**Goal:** Give agents read-only visibility into repository state.

**Deliverables**

- Status, diff, log, branch, and blame operations scoped to a repository root.
- Output limits and safe argument construction without a shell.
- Tests for unusual filenames, large diffs, and untrusted commit messages.

**Acceptance criteria**

- Git arguments are passed as an argument list, never interpolated into a shell.
- Repository boundaries are enforced.
- Commit messages and diffs are treated as untrusted data.
- No mutating Git operation is exposed.

**Non-goals:** Commit, checkout, reset, merge, push, or history rewriting.

## Phase 3 — Policy-enforced terminal server

**Goal:** Support controlled command execution with explicit policy.

**Deliverables**

- Allowlisted command templates with typed arguments.
- No shell invocation; timeouts, output caps, and working-directory confinement.
- Dry-run mode and approval requirements for elevated risk levels.
- Audit events for allowed and denied executions.

**Acceptance criteria**

- Shell metacharacters cannot escape the allowlist.
- Timeouts terminate child processes reliably.
- Denied commands produce a policy error and an audit record.
- Destructive commands require explicit approval.

**Non-goals:** Arbitrary shell access, interactive sessions, background daemons.

## Phase 4 — Read-only database server

**Goal:** Provide parameterized, bounded database access.

**Deliverables**

- Read-only connection profiles configured outside Git.
- Parameterized queries with row, byte, and time limits.
- Schema inspection and query-plan diagnostics.
- Redaction of connection strings and sensitive values.

**Acceptance criteria**

- Write statements are rejected before execution.
- Parameters are never string-concatenated into SQL.
- Result limits are enforced and reported.
- Connection secrets never appear in logs or tool output.

**Non-goals:** Migrations, writes, administrative operations, production access.

## Phase 5 — Tool registry and discovery

**Goal:** Make tool capabilities discoverable and validated.

**Deliverables**

- Registry of MCP servers with health, schema, and capability metadata.
- Startup validation and duplicate-name detection.
- Discovery API for the agent runtime.
- Tests for malformed manifests and unavailable servers.

**Acceptance criteria**

- Invalid schemas prevent registration.
- Health status is observable.
- The agent can list tools without executing them.
- Capability metadata matches enforced policy.

**Non-goals:** A public marketplace, remote installation, or automatic updates.

## Phase 6 — LangGraph orchestration with Ollama

**Goal:** Add a local agent loop over the validated tool plane.

**Deliverables**

- LangGraph state machine for plan, act, observe, and summarize steps.
- Ollama client with configurable local model.
- Tool selection and bounded retry behavior.
- Human approval checkpoints for elevated-risk tools.
- Deterministic tests with a fake model and fake tools.

**Acceptance criteria**

- The graph terminates on success, policy denial, or step limit.
- No tool call bypasses the policy engine.
- Model and tool errors are surfaced without leaking secrets.
- Offline tests do not require a live model.

**Non-goals:** Multi-agent swarms, autonomous destructive actions, cloud models.

## Phase 7 — Observability with Langfuse

**Goal:** Make agent and tool behavior inspectable.

**Deliverables**

- Trace spans for model calls, tool calls, policy decisions, and retries.
- Structured local logs with correlation IDs.
- Optional local Langfuse deployment configuration.
- Redaction rules for prompts, paths, and secrets.

**Acceptance criteria**

- A failed run can be reconstructed from traces.
- Disabling Langfuse leaves local development functional.
- No secrets or full sensitive payloads appear in traces by default.

**Non-goals:** Paid hosted observability, always-on telemetry, user tracking.

## Phase 8 — Evaluation harness and benchmarks

**Goal:** Measure reliability, safety, and performance reproducibly.

**Deliverables**

- Versioned task suites for filesystem, Git, terminal, and database workflows.
- Adversarial suite for traversal, injection, and permission bypass.
- Benchmark runner following `METRICS.md`.
- Regression thresholds and reports with raw evidence.

**Acceptance criteria**

- Safety cases are hard gates.
- Benchmarks record environment, versions, sample size, and raw results.
- Failed runs are reported, not filtered.
- No result is published without a reproduction command.

**Non-goals:** Leaderboard claims, comparisons to unmeasured systems, synthetic
results presented as real.

## Phase 9 — Hardening and release

**Goal:** Prepare a usable, documented release.

**Deliverables**

- Packaging and installation instructions.
- Security review and threat-model update.
- Compatibility matrix and supported platforms.
- Contribution guide and release notes.
- CI for lint, types, tests, security checks, and documentation links.

**Acceptance criteria**

- A new contributor can install and run the test suite from the README.
- Release artifacts are reproducible.
- Known limitations are documented.
- No unverified performance or safety claim appears in release material.

**Non-goals:** Hosted SaaS, enterprise support, or a guaranteed stability policy
before the API is proven.
