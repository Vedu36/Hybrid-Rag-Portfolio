---
name: Agentic Coding
description: Use when planning, implementing, or reviewing multi-step OpenMCP work that needs task decomposition, explicit acceptance criteria, small verified changes, and an evidence-based final report.
---

# Agentic Coding

Use this skill for non-trivial implementation work. It turns a request into an
approved, independently testable change.

## When to use

- A task spans more than one file or more than one logical step.
- Requirements need clarification or acceptance criteria.
- The change touches security, tool contracts, or public behavior.
- The user asks for a plan, implementation, verification, or review.

Do not use this skill for a one-line typo fix unless the user asks for the full
workflow.

## Workflow

### 1. Ground the task

- Read `AGENTS.md`, the relevant docs, and the files involved.
- Inspect `git status` and the current diff.
- Identify existing decisions and user changes to preserve.
- State assumptions explicitly.

### 2. Decompose

Break the task into changes that can be verified independently:

- Prefer one logical behavior per change.
- Separate refactoring from behavior changes.
- Separate documentation from implementation when practical.
- Identify what must not change.
- Name the smallest test that proves each change.

### 3. Plan

Produce a plan with these sections:

```text
Goal:
Current state:
Scope:
Non-goals:
Acceptance criteria:
Files to create or modify:
Implementation steps:
Risks and trade-offs:
Verification:
Approval needed:
```

Rules:

- Acceptance criteria must be observable and testable.
- List files rather than vague areas.
- Call out security implications.
- Call out any new dependency and why it is necessary.
- If two designs are plausible, describe both and recommend one.

### 4. Approval gate

- Wait for approval before modifying files when the user requested a plan or the
  change is non-trivial.
- Do not expand scope after approval without asking.
- If implementation reveals a material design problem, stop and re-plan.

### 5. Implement

- Make the smallest coherent change.
- Preserve unrelated user edits.
- Add or update tests with the behavior.
- Keep naming and style consistent with the surrounding code.
- Do not add abstractions for a single hypothetical use case.
- Do not add secrets, machine-specific paths, or generated caches to Git.

### 6. Verify

Run the narrowest relevant checks first, then the full suite:

```sh
uv run ruff check .
uv run ruff format --check .
uv run pytest
uv run mypy src
```

Also verify:

- The original acceptance criteria, one by one.
- Negative and adversarial cases for security-sensitive changes.
- That documentation matches behavior.
- That no secret or machine-specific value entered the diff.

Report exact commands and outcomes. If a check cannot run, say why.

### 7. Review

Review the diff as if someone else wrote it:

- Correctness and edge cases.
- Security and permission boundaries.
- Regression risk.
- Missing tests.
- Documentation drift.
- Unnecessary complexity.

Use the `reviewer` subagent for an independent pass when available.

### 8. Report

Use this structure:

```text
Implemented:
Evidence:
Not verified / limitations:
Architecture decisions:
Remaining work:
Recommended next task:
```

Separate implemented work from planned work. Never claim a result that was not
observed.

## Acceptance criteria rules

Good acceptance criteria are:

- **Observable:** a command or inspection can confirm them.
- **Specific:** they name the behavior and boundary.
- **Bounded:** they do not imply unrelated cleanup.
- **Testable:** they map to at least one test or documented manual check.

Bad examples:

- "Improve the architecture."
- "Make it robust."
- "Performance is good."

Good examples:

- "A path outside the configured root returns `PolicyDenied` and no file content."
- "`uv run pytest` passes with at least one allow and one deny case for the rule."
- "The command runner rejects shell metacharacters in every argument position."

## Stop conditions

Stop and ask when:

- Requirements are ambiguous or contradictory.
- A destructive action is required.
- A change would affect public behavior or data.
- A new dependency is needed for a non-trivial reason.
- Verification cannot be performed.
- The approved scope is insufficient.

## Anti-patterns

- Planning in the middle of implementation.
- Bundling refactoring, features, and docs into one opaque change.
- Writing tests after claiming completion.
- Treating a passing smoke test as proof of correctness.
- Adding a framework before the second use case exists.
- Reporting expected behavior as measured behavior.
