# Archived: OpenMCP platform design

> **Discontinued.** OpenMCP was an early plan for an MCP-based developer tool
> integration platform. It is no longer maintained and was never implemented
> beyond an empty Python package. This document preserves the original design for
> historical context only. Do not treat anything below as a current plan,
> commitment, or implemented capability.
>
> The active project is the hybrid RAG portfolio in `backend/` and `portfolio/`.
> See [`../../ARCHITECTURE.md`](../../ARCHITECTURE.md) and
> [`../../ROADMAP.md`](../../ROADMAP.md).

## 1. Goals

OpenMCP was intended to provide a local, inspectable bridge between AI agents and
developer environments. The design prioritized:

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

The agent was never to receive direct operating-system access. It could only
request tools that the registry advertised and the policy engine permitted.

## 4. Planes and responsibilities

| Plane | Responsibility | Status |
| --- | --- | --- |
| Control plane | Interpret the task, select tools, manage state, request approval | Never implemented |
| Tool plane | Expose developer capabilities as MCP servers | Never implemented |
| Policy plane | Decide whether a requested capability is allowed | Never implemented |
| Observability plane | Trace decisions, tool calls, latency, and failures | Never implemented |
| Evaluation plane | Measure correctness, safety, reliability, and cost | Never implemented |

## 5. Component responsibilities

| Component | Responsibility | Status |
| --- | --- | --- |
| Agent runtime | LangGraph state machine that plans, calls tools, and summarizes results | Never implemented |
| Tool registry | Discover MCP servers, validate schemas, expose capability metadata | Never implemented |
| Policy engine | Enforce path, command, network, and approval rules; emit audit events | Never implemented |
| Filesystem server | Read-only first; later scoped writes inside configured roots | Never implemented |
| Git server | Inspect status, diffs, history, and branches; writes only with approval | Never implemented |
| Database server | Parameterized read-only queries with row and time limits | Never implemented |
| Terminal server | Execute allowlisted commands without a shell, with timeouts | Never implemented |
| Observability adapter | Emit traces and metrics to Langfuse and local structured logs | Never implemented |
| Evaluation harness | Run versioned task suites and safety cases against the agent | Never implemented |
| Benchmark runner | Execute reproducible performance workloads and store raw results | Never implemented |

## 6. MCP tool contract requirements

Every tool was to define:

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

The registry was to reject tools with missing or malformed schemas. The policy
engine was to reject invocations that exceed declared capabilities.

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

## 8. Package layout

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

Only `__init__.py` and `py.typed` were ever created.

## 9. Key decisions and trade-offs

| Decision | Alternatives | Rationale | Consequence |
| --- | --- | --- | --- |
| MCP as the integration boundary | Custom plugin API | Standard discovery and client interoperability | Protocol overhead and schema discipline |
| Python with uv | pip, Poetry, Conda | Fast, reproducible environments and lockfiles | Requires uv installation |
| Single package initially | Multi-package workspace | Avoid premature packaging complexity | May split when tool servers need independent releases |
| LangGraph deferred for the platform | Adopt immediately in the platform | The platform had no agent behavior or tool plane | The portfolio demo implemented an agent on its own track |
| Ollama as planned inference | Paid hosted models | Local, free, private development | Lower capability than frontier models; must be measured |
| Deny-by-default policy | Allow-by-default with warnings | Security is a core product property | More configuration and approval friction |
| Read-only tools first | Full write access at launch | Limits blast radius while contracts mature | Slower path to full developer workflows |
| Apache-2.0 license | MIT | Explicit patent grant for a developer tool | Longer license and notice obligations |

## 10. Open questions (abandoned)

- Which MCP transport should each tool server use: stdio, HTTP, or both?
- Should each tool server run in its own process, container, or local sandbox?
- How should local credentials be stored and scoped?
- Should filesystem roots be configured per session or per tool?
- How should LLM-as-judge evaluations be calibrated against human review?
- Which Python versions and platforms are supported at launch?
- Is the `openmcp` distribution name available on PyPI?
- How should tool servers be versioned and packaged independently, if needed?
