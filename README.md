# Hybrid RAG Portfolio

An AI engineer portfolio and working reference implementation. A Next.js site is
backed by a FastAPI AI service that provides retrieval-grounded streaming chat,
verified citations, an LLM gateway with routing and caching, a LangGraph agent
with durable memory, real-time operations tracing, reproducible RAG evaluation,
and visitor feedback.

> **Status.** Portfolio phases 1-5 are implemented and covered by automated tests.
> Deployment documentation exists, but no live Vercel/Supabase/Upstash/Groq
> deployment has been verified from this repository. Nothing here is
> production-ready.
>
> **OpenMCP is discontinued.** This repository previously hosted an MCP
> developer-tool platform. That work is no longer maintained. Its design notes
> are archived in [`docs/archive/`](docs/archive/). The `openmcp` distribution
> name and `src/openmcp/` package remain only for import, test, and CI
> compatibility; they are not the product.

## What works

| Area | Implementation | Status |
| --- | --- | --- |
| Site and server boundary | Next.js owns UI, SEO, GitHub content, PDF, admin; FastAPI owns AI concerns; service token stays server-side | **Implemented** |
| Streaming assistant | SSE chat with grounding, citations, and explicit provider errors | **Implemented** |
| Hybrid RAG | FastEmbed dense retrieval + PostgreSQL BM25 + RRF, citation verification, abstention | **Implemented** |
| LLM gateway | Complexity routing, retries with jitter, circuit breakers, token budgets, versioned cache | **Implemented** |
| Agent | LangGraph routing, read-only tools, signed sessions, SQLite/Postgres checkpoints, durable memory, HITL approvals | **Implemented** |
| Operations console | Sanitized request traces, SSE live feed, cache/retrieval/model/tool events, latency percentiles, Langfuse export status | **Implemented** |
| Evaluation | Versioned dataset with targets, measured-only pass/fail, regression comparison, prompt versioning | **Implemented** |
| Feedback | Assistant controls, protected API, Postgres or bounded in-memory store, admin aggregates | **Implemented** |
| Security | Admin session auth, service tokens, input validation, distributed Upstash rate limiting with fallback, categorical prompt-injection signals | **Implemented** |
| Deployment | Vercel + Supabase + Upstash + Groq guide, migrations, environment reference | **Documented; not exercised** |

Evaluation results are reported only from measured runs. The repository contains
one measured cache/gateway benchmark; it does not contain a fabricated
production or model-quality score.

## Quick start

Prerequisites: Python 3.12, [uv](https://docs.astral.sh/uv/), Node.js, and npm.

AI backend:

```sh
cd backend
uv sync
cp .env.example .env
uv run uvicorn portfolio_ai.main:app --reload
```

Site:

```sh
cd portfolio
npm install
cp .env.example .env.local
npm run dev
```

The backend runs without Supabase (lexical retrieval fallback, in-memory cache
and feedback) and without a paid model (local Ollama is the default provider).
Supabase enables pgvector RAG, durable agent memory, and durable feedback. See
[`backend/README.md`](backend/README.md) and
[`portfolio/README.md`](portfolio/README.md) for the full setup.

## Verification

```sh
# Backend
cd backend
uv run ruff check .
uv run ruff format --check .
uv run mypy src
uv run pytest -q

# Site
cd portfolio
npm run lint
npm run typecheck
npm test
npm run build
```

The root `uv run pytest` only smoke-tests the legacy `openmcp` compatibility
package.

## Repository layout

```text
.
├── .github/            # CI for the platform package, backend, and site
├── .opencode/          # OpenCode skills, agents, commands, and policy
├── backend/            # FastAPI AI service (RAG, gateway, agent, ops, evals)
│   ├── evals/          # Versioned eval dataset and benchmark scripts
│   ├── migrations/     # Postgres/pgvector schema
│   ├── src/portfolio_ai/
│   └── tests/
├── benchmarks/         # Benchmark methodology workspace
├── docs/               # Documentation index, ADRs, deployment, archive
├── portfolio/          # Next.js site and admin console
├── src/openmcp/        # Legacy compatibility package (discontinued platform)
├── tests/              # Root package smoke test only
├── AGENTS.md           # Operating contract for coding agents
├── ARCHITECTURE.md     # Implemented architecture and boundaries
├── EVALUATION.md       # Evaluation strategy and current evidence
├── METRICS.md          # Metrics and benchmarking methodology
├── README.md           # Project overview
├── ROADMAP.md          # Project phases and status
├── pyproject.toml      # Legacy package metadata and tooling
└── uv.lock             # Reproducible dependency resolution
```

## Documentation

- [Architecture](ARCHITECTURE.md)
- [Roadmap](ROADMAP.md)
- [Metrics and benchmarking](METRICS.md)
- [Evaluation strategy](EVALUATION.md)
- [Deployment guide](docs/DEPLOYMENT.md)
- [Documentation index](docs/README.md)

## Development principles

- Free and open-source stack only; cloud services are optional integrations.
- Local-first by default: Ollama, in-memory cache, and no mandatory network
  dependency for tests.
- Security and observability are design inputs, not later additions.
- Small, independently testable changes with explicit acceptance criteria.
- No performance or quality claims without reproducible measurements.

See [`AGENTS.md`](AGENTS.md) for the full engineering and agentic coding
contract.

## License

Apache License 2.0. See [LICENSE](LICENSE).
