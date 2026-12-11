---
description: Inspect requirements and produce a scoped implementation plan without modifying files
agent: plan
---

Plan the following OpenMCP task:

$ARGUMENTS

Work read-only. Do not create, edit, or delete files. Do not begin
implementation.

Follow this method:

1. Inspect the repository, `AGENTS.md`, relevant docs, and current Git state.
2. State the current behavior and the gap.
3. Define scope and non-goals.
4. Write acceptance criteria that are observable and testable.
5. List the files to create or modify.
6. Break the work into small, independently verifiable steps.
7. Identify security implications, risks, and trade-offs.
8. Define the verification commands and any manual checks.
9. State whether approval is required before implementation.

Return exactly these sections:

```text
Goal:
Current state:
Scope:
Non-goals:
Acceptance criteria:
Files to create or modify:
Implementation steps:
Security and risks:
Trade-offs:
Verification:
Approval needed:
```

If the requirements are ambiguous, list the questions that must be answered
before implementation. Do not guess and do not implement.
