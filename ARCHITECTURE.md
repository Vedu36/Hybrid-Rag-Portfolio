# Architecture

> **Status: OpenMCP platform design.** The platform itself is at Phase 0; only
> the repository foundation is implemented. A separate portfolio demo under
> `backend/` and `portfolio/` implements hybrid RAG, an LLM gateway, and a
> LangGraph agent. See section 13 and `docs/adr/` for that track. Platform
> components remain planned unless a row says otherwise.

## 1. Goals

OpenMCP should provide a local, inspectable bridge between AI agents and
developer environments. The architecture prioritizes:

1. Clear separation between agent reasoning and tool execution.
2. Standardized tool contracts through MCP.
3. Explicit, enforceable permissions for every capability.
4. Reproducible local development with free and open-source components.
5. Observability and evaluation as first-class concerns.

## 2. Non-goals

- A general-purpose remote code execution service.
- A multi-tenant hosted platform.
- Model training or fine-tuning.
- Replacing existing developer tools or IDEs.
- Supporting every MCP client or transport at launch.
- Autonomous destructive actions without explicit approval.

## 3. System context

```mermaid
flowchart LR
    Dev[Developer] --> Agent[Agent runtime<br/>LangGraph - planned]
    Agent --> Registry[Tool registry<br/>planned]
    Registry --> Policy[Policy engine<br/>planned]
    Policy --> FS[Filesystem MCP server<br/>planned]
    Policy --> Git[Git MCP server<br/>planned]
    Policy --> DB[Database MCP server<br/>planned]
    Policy --> Term[Terminal MCP server<br/>planned]
    FS --> Env[Local developer environment]
    Git --> Env
    DB --> Env
    Term --> Env
    Agent --> Obs[Observability<br/>Langfuse - planned]
    Eval[Evaluation harness<br/>planned] --> Agent
    Bench[Benchmarks<br/>planned] --> Eval
```

The agent never receives direct operating-system access. It can only request
tools that the registry advertises and the policy engine permits.

## 4. Planes and responsibilities

| Plane | Responsibility | Status |
| --- | --- | --- |
| Control plane | Interpret the task, select tools, manage state, request approval | Planned |
| Tool plane | Expose developer capabilities as MCP servers | Planned |
| Policy plane | Decide whether a requested capability is allowed | Planned |
| Observability plane | Trace decisions, tool calls, latency, and failures | Planned |
| Evaluation plane | Measure correctness, safety, reliability, and cost | Planned |

Keeping these planes separate allows the policy engine, tool servers, and agent
runtime to evolve independently.

## 5. Component responsibilities

| Component | Responsibility | Status |
| --- | --- | --- |
| Agent runtime | LangGraph state machine that plans, calls tools, and summarizes results | Planned |
| Tool registry | Discover MCP servers, validate schemas, expose capability metadata | Planned |
| Policy engine | Enforce path, command, network, and approval rules; emit audit events | Planned |
| Filesystem server | Read-only first; later scoped writes inside configured roots | Planned |
| Git server | Inspect status, diffs, history, and branches; writes only with approval | Planned |
| Database server | Parameterized read-only queries with row and time limits | Planned |
| Terminal server | Execute allowlisted commands without a shell, with timeouts | Planned |
| Observability adapter | Emit traces and metrics to Langfuse and local structured logs | Planned |
| Evaluation harness | Run versioned task suites and safety cases against the agent | Planned |
| Benchmark runner | Execute reproducible performance workloads and store raw results | Planned |
| LLM gateway (portfolio) | Complexity routing, versioned Upstash cache, retries, breakers, token budgets | **Implemented** |
| Hybrid RAG (portfolio) | Dense + BM25 retrieval, RRF fusion, citation verification, evals | **Implemented** |
| Agent runtime (portfolio) | LangGraph classify → tools → answer with signed sessions, checkpoints, memory, HITL | **Implemented** |
| Operations console (portfolio) | Live traces, cache/usage/error views, evaluation and feedback surfaces | **In progress (Phase 5)** |
| Operations tracing (portfolio) | Bounded per-request traces, redaction, SSE live feed, optional Langfuse export | **Implemented** |
| Packaging skeleton | Python package, tooling, and documentation foundation | **Implemented** |

## 6. MCP tool contract requirements

Every tool must define:

- A stable, descriptive name and model-facing description.
- JSON Schema for inputs and outputs.
- A documented error taxonomy.
- A risk level: `read`, `write`, `execute`, or `destructive`.
- Whether the operation is idempotent.
- Default and maximum timeouts.
- Output size limits.
- Required capabilities and configured roots or resources.
- Audit metadata that never contains secrets or full sensitive payloads.
- A versioning strategy for backward-incompatible schema changes.

The registry must reject tools with missing or malformed schemas. The policy
engine must reject invocations that exceed declared capabilities.

## 7. Security model

### Trust boundaries

- **Model output is untrusted.** It can propose tool calls and arguments, but it
  cannot grant permissions.
- **Tool output is untrusted.** Files, Git output, database rows, and command
  output may contain prompt injection.
- **The local environment is sensitive.** Credentials, source code, and personal
  data must not leak into logs, traces, or model context.
- **The policy engine is trusted** only if its configuration is trusted and its
  decisions are enforced outside the model.

### Primary threats and controls

| Threat | Control |
| --- | --- |
| Path traversal or symlink escape | Resolve paths, enforce roots, reject escapes |
| Command injection | Argument lists, no shell, allowlists, timeouts |
| Secret exfiltration | Environment-only secrets, redaction, no secret-bearing traces |
| Prompt injection through tool output | Treat output as data, keep policy outside the model, require approvals |
| Resource exhaustion | Output limits, timeouts, row limits, concurrency limits |
| Confused deputy | Bind capabilities to explicit configuration, not model claims |
| Supply-chain compromise | Minimal dependencies, lockfile, review, license checks |

Default posture: **deny**. A tool is unavailable unless it is registered,
schema-valid, and explicitly permitted.

## 8. Current repository layout (main files)

```text
.
├── .opencode/
│   ├── agents/
│   ├── commands/
│   ├── skills/
│   └── opencode.json
├── backend/            # FastAPI portfolio AI demo (implemented separately)
│   ├── evals/
│   ├── migrations/
│   ├── src/portfolio_ai/
│   └── tests/
├── benchmarks/
├── docs/
│   └── adr/            # Portfolio demo decision records 0001-0004
├── portfolio/          # Next.js portfolio demo
├── src/openmcp/
│   ├── __init__.py
│   └── py.typed
├── tests/
│   └── test_package.py
├── .env.example
├── .gitignore
├── .python-version
├── AGENTS.md
├── ARCHITECTURE.md
├── EVALUATION.md
├── LICENSE
├── METRICS.md
├── README.md
├── ROADMAP.md
├── pyproject.toml
└── uv.lock
```

Only the package marker, smoke test, documentation, and OpenCode configuration
are implemented for the OpenMCP platform itself. The portfolio demo is a
separate implementation described in section 13.

## 9. Planned package layout

```text
src/openmcp/
├── __init__.py
├── agent/            # LangGraph orchestration (planned)
├── evals/            # Evaluation harness (planned)
├── observability/    # Tracing and structured logs (planned)
├── policy/           # Capability and permission decisions (planned)
├── registry/         # Tool discovery and schema validation (planned)
└── tools/            # MCP servers and shared tool utilities (planned)
```

This layout is a direction, not a commitment. New packages should appear only
when their first concrete use case exists.

## 10. Key decisions and trade-offs

| Decision | Alternatives | Rationale | Consequence |
| --- | --- | --- | --- |
| MCP as the integration boundary | Custom plugin API | Standard discovery and client interoperability | Protocol overhead and schema discipline |
| Python with uv | pip, Poetry, Conda | Fast, reproducible environments and lockfiles | Requires uv installation |
| Single package initially | Multi-package workspace | Avoid premature packaging complexity | May split when tool servers need independent releases |
| LangGraph deferred for the platform | Adopt immediately in the platform | The platform has no agent behavior or tool plane yet | The portfolio demo implements an agent on its own track; platform orchestration stays at Phase 6 |
| Ollama as planned inference | Paid hosted models | Local, free, private development | Lower capability than frontier models; must be measured |
| Deny-by-default policy | Allow-by-default with warnings | Security is a core product property | More configuration and approval friction |
| Read-only tools first | Full write access at launch | Limits blast radius while contracts mature | Slower path to full developer workflows |
| Versioned app cache + in-memory fallback | No cache, or a vector index | Measurable hit rates, explicit invalidation, optional paid backend | One network hop per lookup; semantic tier is conservative |
| Apache-2.0 license | MIT | Explicit patent grant for a developer tool | Longer license and notice obligations |

## 11. Open questions

- Which MCP transport should each tool server use: stdio, HTTP, or both?
- Should each tool server run in its own process, container, or local sandbox?
- How should local credentials be stored and scoped?
- Should filesystem roots be configured per session or per tool?
- How should LLM-as-judge evaluations be calibrated against human review?
- Which Python versions and platforms are supported at launch?
- Is the `openmcp` distribution name available on PyPI and in the intended
  namespace?
- How should tool servers be versioned and packaged independently, if needed?

## 12. Decision records

Non-trivial decisions should become short ADRs under `docs/adr/` with status,
context, options, decision, and consequences. Portfolio demo decisions are
recorded there; platform decisions are currently listed in section 11. Do not
present a trade-off as free.

## 13. Portfolio demo track

`backend/` (FastAPI) and `portfolio/` (Next.js) are a separate, working demo.
They do not implement the OpenMCP tool plane, policy engine, or MCP servers.

| Area | Implementation | Status |
| --- | --- | --- |
| Site and server boundary | Next.js owns UI/SEO/GitHub/PDF/admin; FastAPI owns AI concerns; service token is server-side | Implemented |
| Grounded assistant | Snapshot retrieval or hybrid RAG, prompt grounding, SSE streaming, citations | Implemented |
| Hybrid RAG | FastEmbed dense retrieval + PostgreSQL BM25 + RRF, citation verification, evals | Implemented |
| LLM gateway | Complexity routing, retries with jitter, circuit breakers, budgets, versioned cache | Implemented |
| Agent | Deterministic routing, read-only tools, signed sessions, SQLite/Postgres checkpoints, Postgres memory, HITL approvals | Implemented |
| Operations console | Live request traces, cache/usage/error views, evaluation and feedback | Trace API and live feed implemented; console in progress |

The demo is still constrained by per-process state for some surfaces (chat
memory, usage ledger, circuit breakers, in-process cache fallback) and by
single-host SQLite checkpoints unless Postgres and Upstash are configured.
Phase 5 adds observability, evaluation, security hardening, and deployment
documentation; it does not claim production readiness.

Decision records:

- `docs/adr/0001-nextjs-fastapi-ai-split.md`
- `docs/adr/0002-hybrid-rag-pipeline.md`
- `docs/adr/0003-llm-gateway-cache.md`
- `docs/adr/0004-agent-orchestration-memory.md`
- `docs/adr/0005-realtime-operations-tracing.md`
