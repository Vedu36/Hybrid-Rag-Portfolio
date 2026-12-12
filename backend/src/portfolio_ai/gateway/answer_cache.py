"""Exact and semantic caches for grounded RAG answers and retrieval results.

Only verified answers are stored: the caller runs citation verification first.
Every payload embeds the knowledge version that produced it. A hit is returned
only when the stored version equals the current version, so an invalidation that
fails to delete a Redis key still cannot leak a stale answer.

The semantic tier embeds the question and compares it with a bounded candidate
set. Upstash does not offer vector indexes, so scoring happens in Python over a
capped set fetched with one ``MGET``.
"""

from __future__ import annotations

import hashlib
from collections.abc import Mapping, Sequence
from typing import Any

from portfolio_ai.gateway.cache import CacheRegistry, SemanticCache
from portfolio_ai.rag.models import ChunkRecord, RerankMode, RetrievalMode, SourceType
from portfolio_ai.rag.search import HybridResult


def _round(value: float | None) -> float | None:
    return round(value, 6) if value is not None else None


def chunk_to_payload(chunk: ChunkRecord) -> dict[str, Any]:
    return {
        "id": chunk.id,
        "documentId": chunk.document_id,
        "documentExternalId": chunk.document_external_id,
        "title": chunk.title,
        "documentTitle": chunk.document_title,
        "sourceType": chunk.source_type,
        "sourceLabel": chunk.source_label,
        "uri": chunk.uri,
        "kind": chunk.kind,
        "content": chunk.content,
        "metadata": dict(chunk.metadata),
        "tokenCount": chunk.token_count,
        "denseScore": _round(chunk.dense_score),
        "bm25Score": _round(chunk.bm25_score),
        "rrfScore": chunk.rrf_score,
        "rerankScore": _round(chunk.rerank_score),
    }


def chunk_from_payload(payload: Mapping[str, Any]) -> ChunkRecord:
    source_type = str(payload.get("sourceType", "github"))
    if source_type not in {"resume", "github"}:
        source_type = "github"
    return ChunkRecord(
        id=str(payload["id"]),
        document_id=str(payload["documentId"]),
        document_external_id=str(payload["documentExternalId"]),
        title=str(payload.get("title", "")),
        document_title=str(payload.get("documentTitle", "")),
        source_type=source_type,  # type: ignore[arg-type]
        source_label=str(payload.get("sourceLabel", "")),
        uri=str(payload["uri"]) if payload.get("uri") else None,
        kind=str(payload.get("kind", "text")),
        content=str(payload["content"]),
        metadata={
            str(key): str(value) for key, value in dict(payload.get("metadata") or {}).items()
        },
        token_count=int(payload.get("tokenCount", 1)),
        dense_score=_optional_float(payload.get("denseScore")),
        bm25_score=_optional_float(payload.get("bm25Score")),
        rrf_score=float(payload.get("rrfScore", 0.0)),
        rerank_score=_optional_float(payload.get("rerankScore")),
    )


def _optional_float(value: object) -> float | None:
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return float(value)
    return None


def result_to_payload(result: HybridResult) -> dict[str, Any]:
    return {
        "originalQuery": result.original_query,
        "rewrittenQuery": result.rewritten_query,
        "retrievalMode": result.retrieval_mode,
        "rerankMode": result.rerank_mode,
        "hits": [chunk_to_payload(hit) for hit in result.hits],
        "denseHits": result.dense_hits,
        "lexicalHits": result.lexical_hits,
        "fusedHits": result.fused_hits,
        "denseScore": result.dense_score,
        "bm25Score": result.bm25_score,
        "abstained": result.abstained,
        "latencyMs": result.latency_ms,
    }


def result_from_payload(payload: Mapping[str, Any]) -> HybridResult:
    hits = payload.get("hits")
    return HybridResult(
        original_query=str(payload.get("originalQuery", "")),
        rewritten_query=str(payload.get("rewrittenQuery", "")),
        retrieval_mode=_retrieval_mode(payload.get("retrievalMode")),
        rerank_mode=_rerank_mode(payload.get("rerankMode")),
        hits=tuple(chunk_from_payload(item) for item in hits if isinstance(item, Mapping))
        if isinstance(hits, list)
        else (),
        dense_hits=int(payload.get("denseHits", 0)),
        lexical_hits=int(payload.get("lexicalHits", 0)),
        fused_hits=int(payload.get("fusedHits", 0)),
        dense_score=float(payload.get("denseScore", 0.0)),
        bm25_score=float(payload.get("bm25Score", 0.0)),
        abstained=bool(payload.get("abstained", False)),
        latency_ms=int(payload.get("latencyMs", 0)),
    )


def _retrieval_mode(value: object) -> RetrievalMode:
    return "lexical" if value == "lexical" else "hybrid"


def _rerank_mode(value: object) -> RerankMode:
    return "llm" if value == "llm" else "rrf"


def filters_fingerprint(
    source_types: Sequence[SourceType],
    kinds: Sequence[str],
    metadata: Mapping[str, str],
) -> str:
    parts = [
        ",".join(sorted(source_types)),
        ",".join(sorted(kinds)),
        ",".join(f"{key}={metadata[key]}" for key in sorted(metadata)),
    ]
    return hashlib.sha256("|".join(parts).encode("utf-8")).hexdigest()[:24]


def history_fingerprint(history: Sequence[tuple[str, str]]) -> str:
    payload = "\n".join(f"{role}:{content}" for role, content in history[-6:])
    return hashlib.sha256(payload.encode("utf-8")).hexdigest()[:24]


class AnswerCache:
    """Two-tier cache for retrieval results and verified answers."""

    def __init__(
        self,
        registry: CacheRegistry,
        *,
        threshold: float,
        max_entries: int,
        namespace: str = "answer",
    ) -> None:
        self._registry = registry
        self._namespace = namespace
        self._semantic = SemanticCache(
            registry,
            namespace=namespace,
            threshold=threshold,
            max_entries=max_entries,
        )

    @property
    def registry(self) -> CacheRegistry:
        return self._registry

    def exact_key(
        self,
        *,
        version: str,
        question: str,
        filters: str,
        history: str,
        limit: int,
        task: str,
        prompt_version: str,
    ) -> str:
        normalized = " ".join(question.split()).lower()
        return self._registry.key(
            "answer-exact",
            self._namespace,
            version,
            normalized,
            filters,
            history,
            limit,
            task,
            prompt_version,
        )

    async def get_exact(self, key: str, *, version: str) -> dict[str, Any] | None:
        payload = await self._registry.get_json("answer-exact", key)
        if payload is None:
            return None
        if payload.get("version") != version:
            # The key already embeds the version; this guards against manual or
            # corrupted writes and makes the stale-read check explicit.
            self._registry.record_miss("answer-exact")
            return None
        return payload

    async def get_semantic(
        self, *, version: str, embedding: Sequence[float]
    ) -> dict[str, Any] | None:
        payload = await self._semantic.lookup(version, embedding)
        if payload is None:
            return None
        if payload.get("version") != version:
            return None
        return payload

    async def store(
        self,
        *,
        version: str,
        question: str,
        exact_key: str,
        embedding: Sequence[float],
        payload: Mapping[str, Any],
        dependencies: Sequence[str],
        exact_ttl_seconds: int,
        semantic_ttl_seconds: int,
        semantic_enabled: bool,
    ) -> None:
        value = dict(payload)
        value["version"] = version
        await self._registry.set_json(
            exact_key, value, ttl_seconds=exact_ttl_seconds, dependencies=dependencies
        )
        if semantic_enabled and embedding:
            await self._semantic.store(
                version,
                query=question,
                embedding=embedding,
                payload=value,
                dependencies=dependencies,
                ttl_seconds=semantic_ttl_seconds,
            )


__all__ = [
    "AnswerCache",
    "chunk_from_payload",
    "chunk_to_payload",
    "filters_fingerprint",
    "history_fingerprint",
    "result_from_payload",
    "result_to_payload",
]
