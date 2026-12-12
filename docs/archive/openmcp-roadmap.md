# Archived: OpenMCP platform roadmap

> **Discontinued.** OpenMCP was an early plan for an MCP-based developer tool
> integration platform. Phases below were never implemented. This file preserves
> the plan for historical context only; it is not an active roadmap and should
> not be started without a new, explicit decision.
>
> The active roadmap is [`../../ROADMAP.md`](../../ROADMAP.md).

## Original phase summary

| Phase | Focus | Status |
| --- | --- | --- |
| 0 | Engineering foundation and agentic coding environment | Complete (repository only) |
| 1 | MCP tool contract and read-only filesystem server | Never implemented |
| 2 | Git inspection server | Never implemented |
| 3 | Policy-enforced terminal server | Never implemented |
| 4 | Read-only database server | Never implemented |
| 5 | Tool registry and discovery | Never implemented |
| 6 | LangGraph orchestration with Ollama | Never implemented |
| 7 | Observability with Langfuse | Never implemented |
| 8 | Evaluation harness and benchmarks | Never implemented |
| 9 | Hardening, packaging, and release | Never implemented |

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
