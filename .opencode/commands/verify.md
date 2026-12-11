---
description: Run tests, linting, formatting, type checks, and repository validation in a read-only subagent
agent: reviewer
subagent: true
---

Verify the current OpenMCP working tree in a read-only child session. Do not
modify files and do not fix failures unless the user explicitly asks for fixes.

1. Inspect `pyproject.toml` and the repository layout to determine the available
   tooling.
2. Run these checks in order, recording a failure but continuing with the
   remaining independent checks:

```sh
uv run ruff check .
uv run ruff format --check .
uv run pytest
uv run mypy src
uv lock --check
git diff --check
git status --short
```

3. If `uv` is unavailable, report that limitation and do not attempt an
   unapproved substitute. The parent agent can decide on a fallback.
4. If a command is not configured for this repository, say so instead of
   inventing a substitute.
5. Check that no `.env` file or secret value is present in the diff.

Report:

```text
Commands run:
Exit codes:
Failures:
Checks not run and why:
Working tree status:
Overall result: PASS | FAIL | INCOMPLETE
```

Never report a check as passed without its actual output or exit code. Never
report expected behavior as verified behavior.
