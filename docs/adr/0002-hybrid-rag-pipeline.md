# ADR 0002: Add a hybrid RAG pipeline backed by Postgres + pgvector and real BM25

- **Status:** Accepted
- **Date:** 2026-12-09
- **Decision owner:** Portfolio maintainer
- **Scope:** `backend/` (FastAPI) and `portfolio/` (Next.js)

## Context

ADR 0001 split the portfolio AI into a Next.js frontend and a Python FastAPI
backend. Retrieval stayed lexical over an in-process content snapshot
(`backend/content/portfolio.json`). That works for curated page content, but it
cannot answer questions about sources that are not in the snapshot: the resume
PDF and the public GitHub repositories.

Four constraints shape the design:

1. **Local-first and free to run.** No mandatory paid cloud service. Embeddings
   and BM25 must run locally or on infrastructure already in use.
2. **Grounded answers.** The assistant must cite verifiable sources and
   abstain when evidence is insufficient, rather than answering from model
   memory.
3. **The boundary from ADR 0001 stands.** MCP-style validation, deny-by-default
   filtering, and untrusted-treatment of tool/output data apply to RAG too.
4. **Groq may substitute for generation.** It has no embedding API, so the
   embedding path must be independent of the generation provider.

A Supabase Postgres project (free tier, Postgres 17 + `pgvector` 0.8.2) is
already provisioned. It is optional infrastructure: the pipeline is dormant
unless `SUPABASE_DB_URL` is configured.

## Options considered

### A. Extend the in-process lexical retriever to fetch PDF/GitHub text at startup

- Pros: no new infrastructure, no new process boundary.
- Cons: every backend process re-fetches and re-parses the corpus; no incremental
  indexing; no BM25 statistics across the corpus; embeddings require a process-
  local vector store with worse recall characteristics than pgvector; restarts
  lose the index.

### B. Managed vector database plus a hosted reranker

- Rejected: adds a paid/mandatory cloud dependency and a second API boundary.
  Violates the local-first constraint.

### C. Hybrid RAG in Postgres: pgvector dense + real BM25 computed in SQL from
term tables, fused with Reciprocal Rank Fusion (chosen)

- Pros: one storage engine for vectors, terms, documents, and audit data;
  incremental indexing by content hash; BM25 uses live document frequencies and
  average chunk length rather than a snapshot; HNSW and GIN indexes give
  bounded query cost; the schema is portable SQL that also runs on a local
  pgvector container for tests.
- Cons: BM25 statistics live in Postgres, so ingestion must maintain
  `rag_chunk_terms` rows; lexical candidate recall depends on the candidate
  window (`RAG_LEXICAL_CANDIDATES`, default 24) rather than scoring the whole
  corpus in SQL; schema changes to embeddings require a migration + reindex.

## Decision

Add `backend/src/portfolio_ai/rag/` as a self-contained pipeline:

1. **Ingestion** (`text.py`, `pdf.py`, `github.py`): bounded pypdf page
   extraction for the resume; GitHub repo metadata + README + manifests fetched
   from `raw.githubusercontent.com` (REST only for the repo list, to avoid
   per-file rate limits). Contextual chunking keeps section headings and page
   metadata with each chunk; SHA-256 content hashes drive deduplication and
   incremental indexing (unchanged documents are skipped).
2. **Embeddings** (`embeddings.py`): local FastEmbed `BAAI/bge-small-en-v1.5`
   (384 dims). Deliberately independent of the generation provider. Changing the
   model or dimension requires a schema migration and a full reindex.
3. **Retrieval** (`repository.py`, `bm25.py`, `search.py`): dense cosine search
   over HNSW, Okapi BM25 over `rag_chunk_terms` with live document frequencies,
   Reciprocal Rank Fusion (`RAG_RRF_K=60`), optional Groq listwise reranking,
   metadata filters validated at the boundary, and evidence gating that
   abstains when no candidate clears the minimum score thresholds.
4. **Generation** (`prompt.py`, `citations.py`, `service.py`): a numbered-source
   grounded prompt, then citation verification. `[n]` markers map to retrieved
   chunks; unknown markers are stripped; an answer with no valid citation is
   replaced with deterministic abstention text. Retrieval query rewriting is a
   separate Groq call from the answer prompt.
5. **Persistence and audit**: `rag_sources`, `rag_documents`, `rag_chunks`,
   `rag_chunk_terms`, `rag_ingestion_runs`, `rag_query_runs`
   (`backend/migrations/0001_rag_schema.sql`), including HNSW cosine and GIN
   indexes. Query audits record hashes, modes, counts, and latency — never
   payloads.
6. **API**: `GET /v1/rag/status`, `POST /v1/rag/ingest`, `POST /v1/rag/search`,
   `POST /v1/rag/chat`, `GET /v1/rag/evals`, all behind the service token.
   Chat SSE gains `citations` and `abstained` events; `meta` gains
   `retrievalMode`/`rerankMode`.
7. **Frontend**: admin integrations page shows RAG status, sources, recent
   ingestion runs, and a retrieval-only evaluation panel; the assistant renders
   verified citations and marks abstentions.
8. **Evaluation** (`evals.py`, `backend/evals/rag_cases.json`): document-level
   Recall@K and MRR (deterministic), citation accuracy (deterministic), and
   faithfulness only when a Groq judge is configured, always labeled
   judge-based.

Fallback behavior: when `SUPABASE_DB_URL` is unset, or the RAG path fails at
query time, `/v1/chat` keeps the ADR-0001 lexical retriever. RAG becomes the
primary retrieval path only when configured.

## Consequences

- **Two retrieval implementations coexist** (lexical snapshot, hybrid RAG).
  This is accepted: the lexical path is the degraded mode and the content
  snapshot remains the canonical site content. If RAG becomes the only path,
  delete the lexical one deliberately.
- **Supabase pooler transaction mode** is incompatible with prepared
  statements; the repository sets `prepare_threshold=None`.
- **Groq costs are bounded but real** when configured: one rewrite call, one
  rerank call, one judge call per query. Without a key, all three degrade to
  deterministic behavior (original query, RRF order, no judge).
- **Faithfulness numbers are judge-based** and must be reported as such; the
  report includes `faithfulnessMethod` and `judgedCases` so consumers cannot
  mistake them for deterministic metrics.
- **Resume ingestion cannot run without the PDF.** `RAG_RESUME_PATH` must stay
  unset until a resume file exists; ingestion reports a per-source error rather
  than failing the process.
- **GitHub unauthenticated REST rate limits** can block repo listing.
  `RAG_GITHUB_TOKEN` is optional but recommended; raw file fetches use a
  separate host and are unaffected.
- **Testing needs a database.** Unit tests use in-memory fakes. Postgres
  integration tests are opt-in via `RAG_TEST_DATABASE_URL` and run against a
  local pgvector container (`postgresql://postgres:postgres@127.0.0.1:55432/portfolio`).

## Verification status (2026-12-09)

- Schema applied to both Supabase (`wqgjxvjvrmibceuprerp`) and the local
  container; tables, HNSW/GIN indexes, and the `vector` extension verified.
- Local end-to-end ingestion of 12 GitHub repositories (90 chunks) with real
  FastEmbed vectors completed in ~49 s; hybrid search returned the expected
  repository first for three probe queries; retrieval-only evaluation over the
  committed dataset measured Recall@5 = 1.0 and MRR = 1.0
  (`backend/evals/rag_eval_2026-12-09.json`).
- Faithfulness and citation accuracy were not exercised in that run
  (retrieval-only, no Groq key). Live app-to-Supabase runtime needs
  `SUPABASE_DB_URL` in `backend/.env`, which must be provided locally; it is
  never committed or pasted into chat.

## Revisit when

- Corpus growth makes the lexical candidate window or per-query Groq calls a
  measurable latency/cost problem.
- A second embedding model is required (schema migration + reindex tooling).
- Conversation memory must persist; `rag_query_runs` is per-query, not a
  session store.
- Deletion/GDPR-style source removal is needed (`rag_sources` cascade is
  implemented but unexposed via API).
