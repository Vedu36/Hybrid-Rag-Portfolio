# ADR 0003: LLM gateway with complexity routing, version-aware caching, and webhook reindexing

- **Status:** Accepted
- **Date:** 2026-12-10
- **Decision owner:** Portfolio maintainer
- **Scope:** `backend/` (FastAPI), `portfolio/` admin UI

## Context

ADR 0002 added a hybrid RAG pipeline over the resume and public GitHub
repositories. Three problems remained:

1. **Every chat request paid for retrieval and generation.** Repeated questions,
   near-duplicate questions, and repeated GitHub/README fetches all re-ran the
   expensive path. There was no measured cache layer.
2. **One model answered everything.** Narrow lookups ("which repo is X?") and
   multi-part design questions used the same Groq model, so cost and latency
   were set by the hardest query in the stream.
3. **GitHub knowledge went stale silently.** Re-ingestion was manual. A push
   could leave the index outdated until an operator pressed a button.

Constraints from `AGENTS.md` still apply: local-first, free to run, no secrets in
Git, deny by default, no fabricated metrics, and no stale or unauthorized
answers. The operator explicitly requested Upstash Redis, so the cache backend
must speak its REST protocol while remaining optional.

## Options considered

### A. No application cache; rely on provider-side caching

- Pros: no extra state, no invalidation problem.
- Cons: Groq/provider caching is opaque, not version-aware, cannot be
  invalidated on re-ingestion, and provides no measurable hit rates. Rejected.

### B. Managed vector index for semantic caching

- Rejected: another paid/binary dependency, and a vector index still needs
  freshness rules. Upstash does not provide ANN search.

### C. Upstash REST cache with an in-memory fallback, versioned keys, and a bounded semantic tier (chosen)

- Pros: optional paid dependency; works in serverless and local processes;
  explicit TTLs and dependency sets; no stale reads even if a delete fails;
  measurable hit rates and invalidation latency; the same protocol is emulated
  locally with Docker for verification.
- Cons: one network hop per cache operation; the semantic tier scores a capped
  candidate set in Python rather than doing ANN search; the in-memory fallback
  is per process and not shared; Upstash free-tier command quotas apply.

## Decision

### 1. Gateway policy layer (`backend/src/portfolio_ai/gateway/`)

- **Routing** (`routing.py`): a deterministic complexity score over query
  length, multi-part markers, code/SQL presence, conversation length, and
  "simple lookup" phrasing. Above `GATEWAY_COMPLEXITY_THRESHOLD` the strong
  model answers; otherwise the fast model does. Helper tasks (rewrite, rerank,
  judge, compress) always use the helper model. A misclassification changes
  cost, not correctness.
- **Resilience** (`resilience.py`): full-jitter exponential backoff with
  per-attempt classification (only retryable statuses retry), plus a per-model
  circuit breaker that opens after N retryable failures, cools down, then
  half-opens. The fallback chain tries the other model before failing.
- **Budgets and usage** (`usage.py`): a rolling UTC-day token budget checked
  before generation, plus per-model/per-task token accounting. Dollar values
  are emitted only when the operator sets published per-million rates;
  otherwise `estimatedCostUsd` stays `null` rather than inventing a price.
- **Compression** (`compression.py`): bounded history and context trimming by
  estimated tokens before the prompt is built.

### 2. Cache tiers and keys (`cache.py`, `answer_cache.py`, `embedding_cache.py`)

| Tier | Key includes | TTL setting |
| --- | --- | --- |
| Exact answer | knowledge version, normalized question, filters, history, limit | `CACHE_EXACT_TTL_SECONDS` |
| Semantic answer | knowledge version + embedding | `CACHE_SEMANTIC_TTL_SECONDS` |
| Retrieval | knowledge version, query, filters, history, limit | `CACHE_RETRIEVAL_TTL_SECONDS` |
| Completion | provider, model, task, temperature, max tokens, messages | `CACHE_EXACT_TTL_SECONDS` |
| Tool result | owner/repo/branch/path | `CACHE_TOOL_TTL_SECONDS` |
| Query embedding | model + normalized query (in-process LRU + TTL) | `CACHE_EMBEDDING_TTL_SECONDS` |

The knowledge version is `database digest : process generation`. The digest
covers source timestamps and document/chunk counts; ingestion invalidates a
dependency (`resume` or `github`, optionally `github:<repo>`). The generation
counter increments before deletion. Every cached answer embeds the version and
is rejected on read if it does not match, so a failed or partial Redis delete
cannot leak a stale answer.

Only citation-verified, non-abstained answers enter the semantic tier. Cached
answers are re-verified against their stored chunks on read; an answer whose
citations no longer resolve is discarded.

### 3. Stampede control

`single_flight` combines a per-key `asyncio.Lock` with a distributed
`SET NX PX` lock. Only the leader computes and writes. Waiters never hold the
local lock; they poll the cache in parallel. A process that loses the
distributed lock also becomes a waiter. Callers re-check the cache after
becoming leader, so a value written by another process is reused instead of
recomputed.

### 4. GitHub freshness

- `POST /v1/webhooks/github` verifies `X-Hub-Signature-256` with HMAC-SHA256 and
  `hmac.compare_digest`, enforces a byte limit, requires the configured owner,
  and fails closed (503) when `GITHUB_WEBHOOK_SECRET` is unset. GitHub cannot
  send the service token, so HMAC is the authentication mechanism for this
  route; all other RAG routes still require the service token.
- `push`, `release`, and `repository` events trigger an incremental reindex of
  one repository in the background. Content hashes skip unchanged documents.
- A reconciliation loop re-reads GitHub every
  `RAG_RECONCILE_INTERVAL_SECONDS` to recover missed webhooks. `0` disables it.
- GitHub REST/raw tool results are cached with the `github` dependency so a
  reindex does not refetch unchanged files.

### 5. Operational surface

Protected routes: `GET /v1/gateway/status`, `GET /v1/cache/health`,
`GET /v1/usage`, `POST /v1/cache/invalidate`, `POST /v1/rag/reconcile`. The
admin panel shows cache tier hit rates, model routing, token usage, avoided
tokens, circuit state, webhook configuration, and invalidation latency.

## Consequences

- **One extra hop per cache operation.** Measured locally at ~4 ms p50 against a
  Docker shim; a live Upstash deployment adds real network latency.
- **The semantic tier is conservative.** The default threshold is `0.93`.
  Measured paraphrase recall is low at that setting (2/6 in the committed
  workload). Lowering it is an operator decision recorded below.
- **The in-memory fallback does not share state across processes.** A
  multi-instance deployment needs Upstash (or another shared backend) for
  invalidation to reach every instance. The generation counter is also
  per-process; cross-instance freshness rests on the database digest and the
  shared dependency deletes.
- **Upstash command volume scales with traffic.** Every lookup is a command;
  free-tier quotas can be exhausted. Stats expose `errors` and `lastError`.
- **gpt-oss models reject `response_format`.** The gateway retries once without
  it, so JSON-mode helpers must tolerate a non-JSON-capable model.
- **Budgets and usage are per process.** A rolling daily budget does not
  aggregate across replicas.

## Verification status (2026-12-10)

Environment: Windows, Python 3.12.16, Docker 29.1.3, `redis:7-alpine`
(`sha256:7f7d30b7…`) and `hiett/serverless-redis-http`
(`sha256:5b0bb923…`) as the local Upstash REST emulation, FastEmbed
`BAAI/bge-small-en-v1.5`. This is **not** a live Upstash account; it verifies
the REST protocol and cache mechanics only.

Command (from `backend/`, with `CACHE_BENCH_URL`/`CACHE_BENCH_TOKEN` set):

```sh
uv run python evals/cache_bench.py
```

Raw output (both re-runs of the final code, same machine and shim):

- `backend/evals/cache_bench_20261210T122500+0000.json`
- `backend/evals/cache_bench_20261210T122955+0000.json`

| Measurement | Sample | Result |
| --- | --- | --- |
| Exact answer cache hit rate | 30 lookups after warm | 1.0 (30/30) both runs |
| Retrieval cache hit rate | 100 lookups, 20 keys | 1.0 (100/100) both runs |
| Semantic paraphrase hit rate @ 0.93 | 6 paraphrases | 0.333 (2/6) both runs |
| Semantic false positives | 6 unrelated questions | 0/6 both runs |
| Invalidation latency | 3 trials, 60 keys seeded per dependency | run 1 p50 18.554 ms (21.364 / 18.554 / 18.352); run 2 p50 19.473 ms (25.391 / 11.307 / 19.473) |
| Stale reads after invalidation | 3 × 60 probes | 0 in both runs |
| Cache round trip (SET) | 100 samples | p50 3.966 ms; 3.666 ms |
| Cache round trip (GET) | 100 samples | p50 3.816 ms; 3.719 ms |
| Stampede suppression | 40 concurrent requests | 1 leader, 39 waits, 40 completions; 942 ms; 913 ms |
| Usage simulation | 60 requests, 6 unique | 54 avoided calls, 57,240 avoided tokens, cost `null` in both runs |

Semantic threshold sweep from the same run (paraphrase hits / unrelated false
positives): 0.80 → 6/0, 0.85 → 6/0, 0.90 → 4/0, 0.93 → 2/0, 0.95 → 2/0,
0.97 → 1/0. The largest similarity between two *different* stored questions in
this set is 0.8394, so a threshold at or below ~0.84 would be able to serve one
question's answer for another. `0.93` is kept as the default for margin; `0.90`
is a documented trade-off (4/6 recall, 0.06 margin) that the operator can select
via `CACHE_SEMANTIC_THRESHOLD`. The probe set is small (6 + 6 questions), so this
is not a claim about general paraphrase recall.

The benchmark measures cache mechanics and control-plane latency only. It does
not measure answer correctness or model quality. Citation verification remains
deterministic and unchanged.

### Superseded runs

Two defects were found by running this benchmark and fixed before the numbers
above were recorded:

- The first run showed **40 leaders for 40 concurrent requests** and reported
  `invalidation p50 = 1575.9 ms`. The single-flight implementation acquired the
  per-key `asyncio.Lock` before checking `locked()`, so every concurrent waiter
  became a leader in turn. The invalidation cost came from deleting dependency
  members one `DEL` per round trip; it now deletes in batches of 500.
- An intermediate run showed 1 leader but `elapsedMs = 941.89` for 40 requests.
  That is the waiter poll interval (`wait_for_json` at 50 ms), not lock
  contention; the value is a property of the polling design, not a regression.

Pre-fix raw artifacts were deleted rather than retained, because they describe
code that no longer exists. The superseded numbers are stated here so the
current result is not presented as the only run. `backend/evals/` keeps the two
re-runs of the fixed code listed above.

Two honesty notes on the table:

- The **exact** and **retrieval** hit rates were measured after a warm-up write,
  so 1.0 is the expected ceiling of a repeat-key workload, not a production hit
  rate. The mixed `cacheStats` from the same runs shows
  `overallHitRate = 0.6456` across all tiers including deliberate misses.
- The invalidation trials delete more than the seeded keys when earlier
  workloads left members in the same dependency set; the first trial reported
  98 deletions for 60 seeded keys. Stale reads were still 0 because the version
  guard rejects anything older than the bumped generation.

## Revisit when

- Live Upstash credentials exist and quota/latency can be measured against the
  real service rather than the local shim (`UPSTASH_REDIS_REST_URL`/`TOKEN`).
- A larger paraphrase/unrelated probe set justifies revisiting the semantic
  threshold with statistical confidence.
- The semantic candidate set approaches `CACHE_SEMANTIC_MAX_ENTRIES`, where
  Python scoring cost or the single `MGET` payload becomes visible.
- Multiple backend replicas require shared budgets, shared circuit state, or a
  cross-instance generation counter.
- Webhook volume requires per-repository queues or deduplication beyond the
  current per-repo reindex.
