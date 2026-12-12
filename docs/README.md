# Documentation

This directory holds project documentation that is too detailed for the root
README.

## Current documents

- [README](../README.md) — project overview and current status.
- [Architecture](../ARCHITECTURE.md) — system design, boundaries, and trade-offs.
- [Roadmap](../ROADMAP.md) — phased implementation plan.
- [Metrics](../METRICS.md) — metric definitions and benchmark methodology.
- [Evaluation](../EVALUATION.md) — evaluation strategy and success criteria.
- [Deployment](DEPLOYMENT.md) — Vercel, Supabase, Upstash, Groq, migrations,
  environment variables, and security checklist.
- [Agent contract](../AGENTS.md) — operating rules for coding agents.
- [ADR 0001](adr/0001-nextjs-fastapi-ai-split.md) — portfolio AI split between
  Next.js and a Python FastAPI service.
- [ADR 0002](adr/0002-hybrid-rag-pipeline.md) — hybrid RAG pipeline backed by
  Postgres + pgvector and real BM25.
- [ADR 0003](adr/0003-llm-gateway-cache.md) — LLM gateway with complexity
  routing, version-aware Upstash caching, resilience, and webhook reindexing.
- [ADR 0004](adr/0004-agent-orchestration-memory.md) — LangGraph agent
  orchestration with signed session isolation, checkpoints, HITL, and durable
  memory.
- [ADR 0005](adr/0005-realtime-operations-tracing.md) — bounded trace store,
  SSE live operations feed, redaction, and optional Langfuse export.

## Planned documents

- Security threat-model updates.
- Evaluation reports with raw evidence from a recorded environment.
- Contribution and release guides.

## Archive

- [OpenMCP platform design](archive/openmcp-platform.md) — discontinued; kept for
  historical context only.
- [OpenMCP platform roadmap](archive/openmcp-roadmap.md) — discontinued phases;
  never implemented.

## Documentation rules

- Label every capability as **Implemented**, **Documented**, **Legacy**, or
  **Planned**.
- Distinguish targets from measured results.
- Link to source files and reproduction commands where possible.
- Do not publish performance or safety claims without evidence.
