---
name: AI System Design
description: Use when designing or reviewing OpenMCP architecture, MCP tool contracts, component boundaries, agent orchestration, security, observability, or trade-offs.
---

# AI System Design

Use this skill to make design decisions explicit, testable, and proportionate to
the problem.

## When to use

- Adding or changing a component boundary.
- Designing an MCP tool contract or capability model.
- Choosing between orchestration, storage, transport, or observability options.
- Reviewing an architecture for security, reliability, or premature complexity.
- Explaining a trade-off to a human reviewer.

## Design workflow

### 1. Frame the problem

- State the user or system need.
- State the constraints: local-first, free to run, Python, security, latency,
  compatibility.
- State what is explicitly out of scope.
- Distinguish implemented, planned, and hypothetical behavior.

### 2. Map the current system

- Identify the components involved and their responsibilities.
- Identify the data flow and trust boundaries.
- Identify what already exists and must be preserved.
- Cite the files or documents that establish the current state.

### 3. Define contracts before internals

For each boundary, define:

- Inputs and outputs, including schemas.
- Error cases and failure semantics.
- Timeouts, limits, and idempotency.
- Permissions and capabilities.
- Observability fields.
- Versioning and compatibility expectations.

Prefer a narrow contract that can evolve over a broad abstraction that guesses
at future needs.

### 4. Model threats and failure modes

- What can be malicious: model output, tool output, files, Git metadata,
  database rows, command output, dependencies.
- What can fail: network, model, tool, policy, storage, process, clock.
- What is the blast radius of each failure?
- What is the safe default when a decision cannot be made?

### 5. Compare options

For each real option, record:

- How it satisfies the constraints.
- Operational cost.
- Security implications.
- Complexity and reversibility.
- What it makes harder later.

At least two options are required when the choice is non-trivial. "Do nothing"
is a valid option.

### 6. Decide and record

Write a short decision record:

```text
Context:
Options:
Decision:
Rationale:
Consequences:
Revisit when:
```

Record it in `ARCHITECTURE.md` or a future ADR. Do not present a trade-off as
free.

## Boundary checklist

- Does the component have one clear responsibility?
- Can it be tested without a live model, network, or production data?
- Does it receive only the data it needs?
- Does it return structured outcomes, including failures?
- Is policy enforced outside the model?
- Can it be replaced without rewriting its consumers?
- Is the abstraction justified by a current use case?

## MCP tool contract checklist

- Stable name and model-facing description.
- JSON Schema for inputs and outputs.
- Risk level: read, write, execute, destructive.
- Capability and resource requirements.
- Timeout, output size, and concurrency limits.
- Error taxonomy.
- Idempotency and side-effect statement.
- Audit metadata with no secrets.
- Versioning strategy.
- At least one allow and one deny test.

## Review checklist

- Are implemented and planned behaviors clearly separated?
- Are trust boundaries explicit?
- Is the default deny?
- Are errors actionable and redacted?
- Is observability sufficient to reconstruct a failure?
- Is the design the smallest one that meets the requirement?
- Are there hidden paid, cloud, or telemetry dependencies?
- Are claims backed by evidence?

## Anti-patterns

- Designing for a scale or multi-tenancy requirement that does not exist.
- Putting policy decisions inside the model prompt.
- Treating a tool schema as documentation instead of an enforced contract.
- Adding a message bus, plugin system, or abstraction layer before the second
  consumer exists.
- Benchmarking planned code.
- Presenting a target as a result.
