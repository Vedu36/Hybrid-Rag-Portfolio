# Deployment guide

This guide covers the portfolio demo: the Next.js site in `portfolio/` and the
FastAPI service in `backend/`. It is written for a free-tier deployment where the
site runs on Vercel, Postgres is Supabase, cache and distributed rate limiting are
Upstash, and inference is Groq (or local Ollama).

> Status: these are deployment instructions, not measured production results.
> Every service below is optional except the backend and its service token. The
> local path (`uv run uvicorn`, Next dev server, in-memory cache, no Langfuse)
> remains the default.

## Topology

```
Browser
  └─ Vercel: Next.js (portfolio/)
       ├─ /api/chat      → SSE proxy, admin/visitor rate limit
       ├─ /api/feedback  → feedback proxy
       └─ /api/admin/*   → admin session + service-token proxy
             │
             └─ FastAPI (backend/) on a long-lived container host
                  ├─ Supabase Postgres + pgvector (RAG, agent memory, feedback)
                  ├─ Upstash Redis REST (LLM/answer cache; optional rate limiter)
                  ├─ Groq (or Ollama) through the LLM gateway
                  └─ Langfuse (optional sanitized trace export)
```

The backend is not deployed as a Vercel function. The chat and operations
surfaces use long-lived SSE streams, the database uses a connection pool, and the
background reconciler/Langfuse exporter are process tasks. Use a container host
with a stable process (Fly.io, Render, Railway, a VPS, or a local machine for a
demo). Vercel hosts the Next.js site only.

## Environment variables

### `portfolio/` (Vercel)

| Variable | Required | Purpose |
| --- | --- | --- |
| `NEXT_PUBLIC_SITE_URL` | Production | Canonical URL, metadata, sitemap. |
| `NEXT_PUBLIC_GITHUB_USERNAME` | Yes | GitHub content source. |
| `AI_BACKEND_URL` | Yes | Public HTTPS URL of the FastAPI service. |
| `AI_BACKEND_TOKEN` | Yes | Shared service token; must equal `SERVICE_TOKEN`. |
| `ADMIN_PASSWORD` | Yes for `/admin` | Long random admin password. |
| `AUTH_SECRET` | Yes for `/admin` | 32+ character session signing secret. |
| `GITHUB_TOKEN` | Optional | Raises the GitHub API rate limit. |
| `UPSTASH_REDIS_REST_URL` | Recommended | Distributed rate limiting on Vercel. |
| `UPSTASH_REDIS_REST_TOKEN` | Recommended | Upstash REST token. |

`AI_BACKEND_TOKEN`, `AUTH_SECRET`, `ADMIN_PASSWORD`, and the Upstash token are
server-only. Never prefix them with `NEXT_PUBLIC_`.

Without Upstash, the rate limiter falls back to an in-process map. That is fine
locally and still limits a single instance, but Vercel may run several instances,
so configure Upstash for production.

### `backend/` (container host)

| Variable | Required | Purpose |
| --- | --- | --- |
| `SERVICE_TOKEN` | Production | Must equal `AI_BACKEND_TOKEN`. |
| `CORS_ORIGINS` | Production | The deployed site origin, comma-separated. |
| `AI_PROVIDER` | Yes | `groq`, `openai`, or `ollama`. |
| `AI_API_KEY` | For Groq/OpenAI | Server-only provider key. |
| `AI_MODEL` | Optional | Defaults per provider. |
| `SUPABASE_DB_URL` | For RAG/agent/feedback | Postgres connection string. |
| `UPSTASH_REDIS_REST_URL` | Optional | Enables the shared HTTP cache. |
| `UPSTASH_REDIS_REST_TOKEN` | Optional | Upstash REST token. |
| `GROQ_API_KEY` | Optional | Faithfulness judge / strong-model routes. |
| `PROMPT_VERSION` | Optional | Prompt variant id (default `v1`). |
| `OPS_ENABLED` | Optional | Enables tracing and the live feed (default `true`). |
| `LANGFUSE_HOST` | Optional | Langfuse ingestion host. |
| `LANGFUSE_PUBLIC_KEY` | Optional | Langfuse public key. |
| `LANGFUSE_SECRET_KEY` | Optional | Langfuse secret key. |
| `AGENT_SESSION_SECRET` | Optional | 32+ characters; enables `/v1/agent/*`. |
| `GITHUB_WEBHOOK_SECRET` | Optional | Enables the GitHub webhook route. |
| `FEEDBACK_ENABLED` | Optional | Accept visitor feedback (default `true`). |

See [`backend/.env.example`](../backend/.env.example) for the complete list and
defaults.

## 1. Supabase Postgres and migrations

1. Create a Supabase project and copy the database connection string.
2. Enable pgvector (the migrations do this) and apply, in order:

   ```sh
   psql "$SUPABASE_DB_URL" -f backend/migrations/0001_rag_schema.sql
   psql "$SUPABASE_DB_URL" -f backend/migrations/0002_agent_memory.sql
   psql "$SUPABASE_DB_URL" -f backend/migrations/0003_feedback.sql
   ```

   With the Supabase CLI, `supabase db push` after copying these files into its
   migrations directory is equivalent.
3. Seed the corpus once with `POST /v1/rag/ingest` (service token required) or
   let the GitHub reconciler run. The resume source is ingested from the
   configured content file.
4. Set `SUPABASE_DB_URL` on the backend. When it is unset, the service runs with
   lexical retrieval, in-memory feedback, and no durable agent memory.

Use the pooler connection string for a container host. If the host is outside
Supabase and the pooler requires IPv4, use the Supabase pooler host rather than
the direct database host.

## 2. Upstash

Create one Redis database and copy its REST URL and token.

- Backend: set `UPSTASH_REDIS_REST_URL` and `UPSTASH_REDIS_REST_TOKEN` to enable
  the shared completion/answer cache. Set `CACHE_BACKEND=upstash` to fail at
  startup when credentials are missing; `auto` (default) falls back to memory.
- Vercel: set the same two variables to enable distributed rate limiting for
  chat, feedback, and admin login. A Redis failure falls back to the in-process
  limiter rather than taking the site down.

## 3. Groq

```sh
AI_PROVIDER=groq
AI_API_KEY=...            # server-only
AI_MODEL=openai/gpt-oss-120b
GROQ_API_KEY=...          # optional faithfulness judge
```

`AI_BASE_URL` may stay empty for Groq; it defaults to
`https://api.groq.com/openai/v1`. Local Ollama remains the free default:
`AI_PROVIDER=ollama` and `AI_BASE_URL=http://127.0.0.1:11434`.

## 4. Backend container

Build from `backend/` with Python 3.12:

```sh
uv sync --frozen
uv run uvicorn portfolio_ai.main:app --host 0.0.0.0 --port 8000
```

Health check: `GET /v1/health` (no token). Keep one process or scale stateless
replicas; operations traces are per process and bounded. If you run multiple
replicas, use Langfuse or a shared event service for a single timeline.

Set a generous proxy read timeout (at least the SSE stream duration) and disable
response buffering for `/v1/chat`, `/v1/agent/chat`, and `/v1/ops/stream`.
The Next.js routes already send `X-Accel-Buffering: no` and `no-transform`.

## 5. Vercel (Next.js)

1. Import the repository and set the project root to `portfolio/`.
2. Add the environment variables above for Production and Preview.
3. Deploy. The build runs `next build`; no database access is required at build
   time.
4. Point `AI_BACKEND_URL` at the running backend and redeploy so the server-only
   value is picked up.

`/admin` requires both `ADMIN_PASSWORD` and `AUTH_SECRET`; otherwise the login
route returns 503 by design.

## 6. Verification after deployment

Run these against the deployed URLs:

```sh
curl -fsS https://<backend>/v1/health
curl -fsS -H "X-Service-Token: $SERVICE_TOKEN" https://<backend>/v1/gateway/status
curl -fsS -H "X-Service-Token: $SERVICE_TOKEN" https://<backend>/v1/rag/status
curl -fsS -H "X-Service-Token: $SERVICE_TOKEN" "https://<backend>/v1/rag/evals?generate=false&judge=false&k=5"
```

Then in the browser:

1. Ask the assistant a question; confirm streaming text and citations.
2. Click a feedback button; reload `/admin/ops` and confirm the response appears.
3. Open `/admin/ops`; confirm `X-Trace-Id`-backed request rows, cache events,
   retrieval events, and the live SSE feed.
4. Confirm an unauthenticated `/admin` visit redirects to login.

## Security checklist

- [ ] `SERVICE_TOKEN` is set and matches `AI_BACKEND_TOKEN`; it is not exposed to
      the browser.
- [ ] `AUTH_SECRET` is at least 32 characters and unique per environment.
- [ ] `ADMIN_PASSWORD` is long and random.
- [ ] `CORS_ORIGINS` lists only the deployed site.
- [ ] Upstash credentials are configured so public routes are limited across
      instances.
- [ ] Backend runs behind HTTPS; no provider key or database URL is in Git.
- [ ] Migrations were applied before enabling RAG, agent memory, or feedback.
- [ ] Langfuse keys are optional and unset unless export is intended.

## Known limitations

- Operations traces are a bounded in-process ring buffer. They disappear on
  restart and are not shared between replicas.
- Trace events never include prompts, answers, retrieved text, or session ids.
  Debugging a specific answer still requires application logs or an external
  trace backend.
- Feedback comments are visitor text. They are escaped by React and never logged,
  but operators should treat them as untrusted.
- Rate limiting is fixed-window. Upstash is recommended; the in-process fallback
  is per instance.
- The Vercel edge/runtime may cap SSE duration. Keep the Next.js proxy routes on
  the Node.js runtime and test the platform's stream timeout before relying on a
  long-open operations feed.
