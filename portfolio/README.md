# Vedant Agarawal — AI Engineer Portfolio

A production-minded portfolio built with Next.js, TypeScript, Tailwind CSS,
Motion, GSAP, and Three.js. Next.js owns the site, the UI, GitHub data, the
resume PDF, and the operations console. Every AI concern lives in a separate
Python FastAPI service in `../backend`.

The application lives in `portfolio/` inside the Hybrid RAG Portfolio
repository. It is a self-contained Next.js app and does not modify the Python
project at the repository root.

## What is implemented

- Animated landing page with a Three.js neural scene and Motion entrance effects.
- About, Experience, Skills, Projects, project case studies, Resume, and
  Assistant pages.
- Filterable/searchable project explorer and interactive case-study tabs with a
  GSAP-animated architecture map.
- Live GitHub profile and repository data, cached and tagged for on-demand
  revalidation. The UI has explicit fallback states when GitHub is unreachable.
- Streaming assistant served by the FastAPI AI backend, which retrieves from the
  portable portfolio snapshot and streams from a local Ollama server or any
  OpenAI-compatible endpoint. Provider errors are surfaced; there is no
  canned-response fallback.
- Optional hybrid RAG over the resume PDF and public GitHub repositories
  (pgvector + BM25 + RRF) with verified `[n]` citations and deterministic
  abstention when Supabase is configured.
- A signed-session LangGraph agent (`/v1/agent/*`) with deterministic routing,
  read-only retrieval tools, durable Postgres memory, and human-in-the-loop
  approval for delete operations. Chat is additive; `/v1/chat` is unchanged.
- Server-generated resume PDF from the same content used by the site.
- Protected `/admin` console with signed HttpOnly sessions, live backend/GitHub
  probes, content inventory, cache revalidation, backend content reload, and a
  gateway card showing cache hit rates, model routing, token usage, circuit
  state, and webhook/reconciliation status.
- Real-time operations console at `/admin/ops`: sanitized request traces stream
  over SSE, with retrieval/cache/model/tool/approval events, latency percentiles,
  errors, Langfuse export status, and visitor-feedback aggregates.
- Assistant feedback controls (helpful/unhelpful) proxied to the backend and
  stored durably when Supabase is configured.
- GitHub webhook and scheduled reconciliation stay wired through the backend so
  indexed repository knowledge does not go stale silently.
- Security headers, input validation, distributed Upstash rate limiting when
  configured, read-only assistant boundaries, and categorical prompt-injection
  signals in traces.

## Two deployables

| Part | Directory | Responsibility |
| --- | --- | --- |
| Frontend | `portfolio/` | Pages, components, styling, GitHub data, resume PDF, admin console, SSE proxy, rate limiting |
| AI backend | `backend/` | Content ingestion, retrieval, prompt grounding, LLM gateway, streaming, cache, bounded memory, diagnostics, retrieval evals |

The browser only talks to the Next.js origin. `/api/chat`, `/api/health`, and the
admin routes call the backend from the Next.js server and attach the shared
service token, so provider keys and tokens never reach the client. See
`../docs/adr/0001-nextjs-fastapi-ai-split.md` for the reasoning and trade-offs.

## Stack

| Layer | Choice |
| --- | --- |
| Framework | Next.js 16 (App Router), React 19 |
| Language | TypeScript |
| Styling | Tailwind CSS 4 |
| Animation | Motion, GSAP, Three.js |
| Validation | Zod |
| PDF | pdf-lib |
| Tests | Vitest |
| AI backend | Python 3.12, FastAPI, httpx, Pydantic, uv |

## Quick start

Node.js 20.9+ is required. This project was developed against Node 24. The AI
backend needs Python 3.12 and [uv](https://docs.astral.sh/uv/).

```bash
# 1. AI backend
cd backend
cp .env.example .env
uv sync
uv run uvicorn portfolio_ai.main:app --reload --port 8000

# 2. Frontend (new terminal)
cd portfolio
npm install
cp .env.example .env.local
npm run dev
```

Open `http://localhost:3000`.

The site renders and builds without environment variables. The assistant needs
the backend plus a reachable provider, and the admin console needs credentials.

### Local AI assistant (default)

```bash
ollama pull llama3.2
ollama serve
```

```dotenv
# backend/.env
AI_PROVIDER=ollama
AI_BASE_URL=http://127.0.0.1:11434
AI_MODEL=llama3.2
SERVICE_TOKEN=long-random-token

# portfolio/.env.local
AI_BACKEND_URL=http://127.0.0.1:8000
AI_BACKEND_TOKEN=long-random-token
```

### Hosted OpenAI-compatible provider

```dotenv
# backend/.env
AI_PROVIDER=openai
AI_BASE_URL=https://your-provider.example/v1
AI_MODEL=your-model
AI_API_KEY=server-only-key
SERVICE_TOKEN=long-random-token

# portfolio/.env.local
AI_BACKEND_URL=https://your-ai-backend.example
AI_BACKEND_TOKEN=long-random-token
```

`AI_API_KEY` is read only by the Python service. It is never set in Vercel and
never reaches the browser.

## Environment variables

### Frontend (`portfolio/.env.local`)

| Variable | Required | Purpose |
| --- | --- | --- |
| `NEXT_PUBLIC_SITE_URL` | Production | Canonical site URL used by metadata and the sitemap. |
| `NEXT_PUBLIC_GITHUB_USERNAME` | No | GitHub username. Defaults to `Vedu36`. |
| `NEXT_PUBLIC_CONTACT_EMAIL` | No | Adds an email link. Otherwise contact falls back to GitHub. |
| `GITHUB_TOKEN` | No | Raises the GitHub API rate limit. Server-only. |
| `AI_BACKEND_URL` | Assistant | Base URL of the FastAPI service. Default `http://127.0.0.1:8000`. |
| `AI_BACKEND_TOKEN` | Assistant | Shared service token. Must match `SERVICE_TOKEN`. Server-only. |
| `ADMIN_PASSWORD` | Admin | Admin console password. |
| `AUTH_SECRET` | Admin | HMAC signing secret, at least 32 characters. |

### Backend (`backend/.env`)

See `backend/README.md` and `backend/.env.example` for the full list: provider
selection, content file or URL, retrieval limit, cache TTL, memory bounds, and
the service token.

Generate secrets:

```bash
node -e "console.log(require('crypto').randomBytes(32).toString('hex'))"
python -c "import secrets; print(secrets.token_urlsafe(32))"
```

## Content snapshot

`src/lib/site.ts` remains the canonical, typed source of portfolio content. The
backend must not import TypeScript, so a generated JSON snapshot is committed:

```bash
cd portfolio
npm run content:export   # writes ../backend/content/portfolio.json
npm run content:check    # fails if the snapshot is stale
```

`src/lib/content-snapshot.test.ts` compares the snapshot to `site.ts`, so a
content edit that skips `content:export` fails the test suite. The admin console
can reload the backend from the snapshot without a backend redeploy.

## Admin console

Visit `/admin/login` after setting both `ADMIN_PASSWORD` and `AUTH_SECRET`.
Sessions are signed with HMAC-SHA256, stored in an HttpOnly, SameSite=Strict
cookie, and expire after eight hours. Login attempts are rate limited.

The console is intentionally not a runtime CMS. Content is typed and file-backed
in `src/lib/site.ts`; the console provides diagnostics, inventory, cache
revalidation, a backend content reload, and a RAG gateway panel. A content change
requires a deploy plus `npm run content:export`.

The gateway panel reads `GET /v1/gateway/status` through the server-side admin
proxy and can POST `/v1/rag/reconcile`. It shows per-tier cache hit rates, which
model answered, tokens used and avoided, budget usage, circuit-breaker state, and
whether GitHub webhooks/reconciliation are configured. Cost appears as a dollar
figure only when the backend operator has set token prices; otherwise the panel
shows tokens and a "no price configured" label rather than inventing a rate.

`/admin/ops` proxies the backend trace history and live SSE feed. Request rows
open a sanitized timeline; prompts, answers, retrieved text, and session ids are
never recorded. The page also reads feedback aggregates. Rate-limiting state is
per process unless `UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN` are
set on Vercel. See [`../docs/DEPLOYMENT.md`](../docs/DEPLOYMENT.md).

## Verification

Frontend, run from `portfolio/`:

```bash
npm run lint
npm run typecheck
npm test
npm run content:check
npm run build
```

Backend, run from `backend/`:

```bash
uv run ruff check .
uv run ruff format --check .
uv run pytest
uv run mypy src
```

Frontend tests cover session signing and tampering, password comparison,
rate-limit windows, API client URL/token handling, SSE parsing across chunk
boundaries, content-snapshot drift, site content invariants, date/URL utilities,
and PDF generation. Backend tests cover configuration clamps, retrieval, prompt
grounding, provider streaming with mocked transports, cache and memory bounds,
authorization, ingestion, diagnostics, and retrieval evals. All tests are
deterministic and do not require network access.

## Deployment on Vercel

1. Import the repository and set the project root to `portfolio`.
2. Set `NEXT_PUBLIC_SITE_URL` to the production domain.
3. Set `ADMIN_PASSWORD` and a 32+ character `AUTH_SECRET`.
4. Deploy the AI backend separately (see `backend/Dockerfile`) with
   `AI_PROVIDER`, `AI_BASE_URL`, `AI_MODEL`, `AI_API_KEY`, and `SERVICE_TOKEN`.
5. Set `AI_BACKEND_URL` and the same `AI_BACKEND_TOKEN` on Vercel.
6. Optionally set `GITHUB_TOKEN` and `NEXT_PUBLIC_CONTACT_EMAIL`.
7. Deploy. The default build command (`next build`) and output are standard.

`/api/health` reports frontend and backend configuration state without exposing
secret values. Use it for a lightweight deployment probe.

## Architecture

```text
portfolio/src/
  app/
    (site)/            Public pages and shared site chrome
    admin/             Login plus protected console routes
    api/               Chat SSE proxy, health, resume, protected admin endpoints
  components/
    admin/             Console UI and client actions
    assistant/         Streaming chat interface
    graphics/          Three.js hero scene
    home/              Hero and marquee sections
    projects/          Cards, explorer, case-study tabs, architecture map
    site/              Header, footer, command palette, scroll progress
    skills/            Interactive skill explorer
    ui/                Shared primitives
  lib/
    api/
      config.ts        Backend URL/token resolution and safe fallbacks
      server.ts        Server-only backend client
      sse.ts           Typed SSE parser for chat events
      types.ts         Contracts mirroring the Python API
    auth.ts            Session-cookie helpers
    github.ts          Cached GitHub snapshot and diagnostics
    rate-limit.ts      In-memory fixed-window limiter
    resume-pdf.ts      Server-side PDF generation
    session.ts         HMAC session tokens and cookie options
    site.ts            Canonical typed portfolio content

backend/src/portfolio_ai/
  api/                 Chat, ops, SSE, and shared dependencies
  cache.py             TTL cache
  config.py            Settings, clamps, provider resolution
  content.py           Snapshot loading, validation, chunking
  evals.py             Deterministic retrieval evaluation
  llm.py               Ollama and OpenAI-compatible streaming gateway
  memory.py            Bounded in-memory conversation store
  orchestrator.py      Retrieve, ground, stream, remember
  prompt.py            Grounded system prompt
  retrieval.py         Lexical retrieval baseline
  schemas.py           API and content contracts
```

### Security posture

- Admin credentials and provider keys are read from server-only environment
  variables and never rendered.
- The service token is server-only on both sides and compared in constant time
  by the backend.
- Session tokens are signed, compared in constant time, and expiry-checked.
- Tool-free assistant: the chat path cannot read files, run commands, or access
  a database beyond the configured content snapshot.
- Chat input is schema-validated, length-bounded, message-count-bounded, and
  rate-limited in Next.js.
- Backend ingestion only reloads the configured file or the configured
  `CONTENT_SOURCE_URL`; arbitrary URLs are rejected to prevent SSRF.
- GitHub and AI diagnostics return status, latency, and model names only.
- Security headers are set in `next.config.ts`.
- Resume and content export responses are generated from typed source data.

### Known constraints

- Rate limiting is in-memory in Next.js. On serverless or multi-instance
  deployments each instance has its own counter; use a shared store for strict
  global limits.
- `/v1/chat` conversation memory, the usage ledger, circuit-breaker state, and
  the default cache are per process. Use Upstash for a shared cache; agent
  checkpoints are SQLite on one host or Postgres when configured.
- The default `/v1/chat` path retrieves from the lexical snapshot. With
  `SUPABASE_DB_URL` configured, `/v1/rag/*` and the RAG-backed path use hybrid
  dense + BM25 retrieval; without it the RAG endpoints return 503 instead of
  pretending to be hybrid.
- GitHub data and the resume depend on outbound network access during build or
  revalidation. Both have explicit fallback behavior.
- The assistant answers only from portfolio content and cannot browse the web.
- The operations console does not write content at runtime by design.

## License

Apache-2.0, consistent with the parent repository.
