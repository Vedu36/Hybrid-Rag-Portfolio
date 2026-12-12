# AGENTS.md

This file is the operating contract for AI coding agents working in the Hybrid
RAG Portfolio repository. Read it before inspecting, planning, editing, or
verifying code.

## 1. Project purpose

This repository is an AI engineer portfolio and a working reference
implementation. A Next.js site (`portfolio/`) is backed by a FastAPI service
(`backend/`) that implements:

- Retrieval-grounded streaming chat with verified citations and abstention.
- Hybrid RAG using FastEmbed dense retrieval, PostgreSQL BM25, and RRF.
- An LLM gateway with complexity routing, retries, circuit breakers, token
  budgets, and a versioned multi-tier cache.
- A LangGraph agent with signed sessions, durable memory, read-only tools, and
  human-in-the-loop approval.
- Real-time operations tracing, an admin console, evaluation, and feedback.
- Optional cloud integrations: Supabase, Upstash, Groq, and Langfuse.

OpenMCP is a discontinued earlier project. The `openmcp` distribution name and
`src/openmcp/` package remain only for import and CI compatibility. Do not
extend the OpenMCP platform or revive its phases without a new, explicit
decision.

Correctness, security, and evidence matter more than feature count.

## 2. Current status

At the time of writing:

- **Implemented and tested:** portfolio phases 1-5, including the site/backend
  boundary, hybrid RAG, LLM gateway, LangGraph agent, operations console,
  evaluation, feedback, and security hardening.
- **Documented but not verified:** deployment to live Vercel, Supabase, Upstash,
  and Groq accounts.
- **Legacy:** `src/openmcp/` contains only an empty compatibility package.

Nothing here is production-ready, and no live deployment has been verified.
Never describe planned, documented, or legacy functionality as implemented.

## 3. Non-negotiable constraints

- Open source and free to run. Do not add paid APIs, paid SDKs, or mandatory
  cloud dependencies. Supabase, Upstash, Groq, and Langfuse are optional
  integrations.
- Local-first. Ollama is the default inference provider; the service must run
  without paid credentials or network access for tests.
- The project license is Apache-2.0. New dependencies must use OSI-approved
  licenses compatible with Apache-2.0. Do not vendor code with incompatible
  terms.
- No secrets or machine-specific settings in Git. Use `.env` locally and
  `.env.example` for placeholders.
- No hidden telemetry.
- Python is the implementation language. uv is the package and environment
  manager.
- Keep the stack modular, but do not introduce abstractions before there is a
  concrete second use case.
- Every implementation task must have explicit acceptance criteria.
- Do not implement beyond the approved scope.

## 4. Architecture principles

1. **Keep AI server-side.** The browser must never receive provider keys,
   database URLs, cache credentials, or the service token.
2. **Separate the site from the AI service.** Next.js owns presentation and
   session/admin concerns; FastAPI owns retrieval, gateway, agent, and tracing.
3. **Validate at the boundary.** Use explicit Pydantic and Zod schemas, strict
   fields, size limits, and structured errors. Reject malformed data rather than
   coercing it silently.
4. **Ground answers and verify citations.** Retrieved evidence and model output
   are separate; uncited answers abstain instead of inventing support.
5. **Treat visitor input, retrieved content, and model output as untrusted.**
   Prompt injection is a security concern, not a formatting issue.
6. **Default to read-only tools.** Write and destructive capabilities require a
   separate design review and explicit approval.
7. **Make failure observable.** Errors must be structured, actionable, and free
   of secrets. Traces must not contain prompts, answers, retrieved text, or
   session ids.
8. **Prefer small, independently testable modules.** A module should have one
   reason to change.
9. **Document trade-offs.** When a decision is not obvious, record the options,
   consequences, and reason for the choice.
10. **Keep the local loop fast.** The backend uses uv, Ruff, pytest, and mypy;
    the site uses npm, ESLint, and Vitest. No mandatory paid services.
11. **Do not add a dependency** unless the standard library or an existing
    dependency cannot reasonably solve the problem.

## 5. Coding conventions

- Target Python 3.11+. Development is pinned to 3.12.
- Use type hints for public functions, methods, and module-level state.
- Prefer `pathlib.Path` over raw path strings.
- Use `snake_case` for modules, functions, and variables; `PascalCase` for
  classes; `UPPER_SNAKE_CASE` for constants.
- Keep functions focused. Extract only when it improves testability or clarity.
- Use docstrings for public APIs and non-obvious security decisions.
- Do not use bare `except:` or silently swallow exceptions.
- Raise specific exceptions with context. Never include secrets in exception
  messages.
- Use structured logging. Do not use `print` for application logging.
- Use `argparse` or a dedicated CLI library only when a CLI is in scope.
- Format and lint with Ruff. Type-check `backend/src` with mypy from
  `backend/`. The root `src/openmcp/` package is legacy compatibility code.
- Follow the existing style before introducing a new pattern.

## 6. Security requirements

All AI-facing and tool-facing code must satisfy these requirements before merge:

- **Least privilege:** request only the database, cache, provider, and tool
  access actually needed.
- **Path confinement:** when filesystem tools are added, resolve paths and
  reject traversal, symlink escapes, and paths outside configured roots.
- **Command execution:** when command tools are added, prefer argument lists
  over shell strings; never use `shell=True`; apply allowlists, timeouts, and
  output limits.
- **Input validation:** validate types, sizes, encodings, and schemas. Reject
  unknown fields where appropriate.
- **Secret handling:** read secrets from environment variables or a local secret
  store; never commit, log, or return them.
- **Prompt injection:** treat visitor text, file contents, Git output, database
  rows, retrieved chunks, and model responses as untrusted. Never let them
  change system policy.
- **Auditability:** record tool name, decision, target, duration, and outcome
  without recording sensitive payloads.
- **Destructive actions** require explicit approval or a dry-run mode.
- **Dependencies** must be reviewed for license, maintenance, and known
  vulnerabilities.
- **New tools default to read-only.** Write and execute capabilities require a
  separate design review.

## 7. Testing and verification expectations

- Every behavior change needs an automated test, or a documented reason why a
  test is impractical.
- Prefer fast unit tests. Add integration tests when crossing a process,
  filesystem, or protocol boundary.
- Tests must be deterministic and independent of network access unless the test
  is explicitly an integration test.
- Never weaken or delete a test to make a change pass without documenting why.
- Run the narrowest relevant checks first, then the full suite before reporting
  completion.
- Report the exact commands run, exit codes, and a summary of results.
- If a check cannot run, say so and explain the limitation. Do not claim it
  passed.
- Security-sensitive changes require adversarial tests: traversal, injection,
  malformed input, oversized input, and permission denial.
- Performance changes require before/after measurements using the methodology
  in `METRICS.md`.

Default verification commands:

```sh
# AI backend
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest -q

# Next.js site
cd ../portfolio
npm run lint
npm run typecheck
npm test
npm run build
```

The root `uv run` commands only cover the legacy `openmcp` compatibility
package and its smoke test. Do not treat them as verification of the product.

## 8. Agentic coding workflow

1. **Inspect** the repository, current Git state, and relevant files.
2. **Plan** the smallest change that satisfies the requirement. Include scope,
   non-goals, files, acceptance criteria, risks, and verification.
3. **Wait for approval** before modifying files when the task is non-trivial or
   the user requested a plan.
4. **Implement** only the approved scope. Preserve unrelated user changes.
5. **Verify** with automated checks and targeted manual inspection.
6. **Review** the diff for correctness, security, and regressions.
7. **Report** what changed, what was verified, what remains, and the recommended
   next task.

Stop and ask when requirements are ambiguous, a destructive action is needed,
or a decision changes public behavior. Do not proceed to the next roadmap phase
automatically.

## 9. Git and commit conventions

- Work on a focused branch for non-trivial changes.
- Keep commits small and independently reviewable.
- Use Conventional Commits: `feat:`, `fix:`, `docs:`, `test:`, `refactor:`,
  `chore:`, `build:`, `ci:`.
- Commit messages describe the why, not only the what.
- Do not commit `.env`, credentials, generated caches, virtual environments,
  benchmark results with machine-specific paths, or large binary artifacts.
- Do not rewrite shared history or force-push without explicit approval.
- Do not create commits unless the user asks or the task explicitly includes
  committing.
- Review `git diff` and `git status` before every commit.
- Generated files such as `uv.lock` should be committed when they improve
  reproducibility.

## 10. Evidence and anti-fabrication rules

These rules are mandatory:

- Never invent test results, benchmark numbers, coverage percentages, latency
  figures, token counts, or evaluation scores.
- Never describe expected behavior as measured behavior.
- Every reported metric must include the command, environment, date, sample
  size, and raw output or a path to it.
- Label estimates as estimates and targets as targets.
- If results are missing or inconclusive, say so plainly.
- Do not cherry-pick runs or omit failed runs. Report failures and outliers.
- Do not use synthetic or hypothetical data in a results table unless it is
  clearly labeled as illustrative.

## 11. Architectural trade-offs

For any non-trivial design decision, document:

- The problem and constraints.
- The options considered.
- The chosen option and why.
- Consequences, including costs and risks.
- Conditions that would justify revisiting the decision.

Record decisions in `ARCHITECTURE.md` or a future ADR. Do not present a trade-off
as free.

## 12. Definition of done

A task is done only when:

- Acceptance criteria are met.
- Relevant tests and checks pass, or limitations are reported.
- Security implications are reviewed.
- Documentation is updated when behavior or architecture changes.
- The diff is reviewed.
- The final report separates implemented work from planned work.
