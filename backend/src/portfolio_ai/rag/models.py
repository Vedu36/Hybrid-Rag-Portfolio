"""Shared records for the RAG repository and retrieval pipeline."""

from __future__ import annotations

from dataclasses import dataclass, field, replace
from typing import Literal

SourceType = Literal["resume", "github"]
RunStatus = Literal["running", "succeeded", "partial", "failed"]
RetrievalMode = Literal["hybrid", "lexical"]
RerankMode = Literal["llm", "rrf"]


@dataclass(frozen=True, slots=True)
class SourceSpec:
    source_type: SourceType
    external_id: str
    label: str
    uri: str | None = None
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class SearchFilter:
    source_types: tuple[SourceType, ...] = ()
    kinds: tuple[str, ...] = ()
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ChunkRecord:
    id: str
    document_id: str
    document_external_id: str
    title: str
    document_title: str
    source_type: SourceType
    source_label: str
    uri: str | None
    kind: str
    content: str
    metadata: dict[str, str]
    token_count: int
    dense_score: float | None = None
    bm25_score: float | None = None
    rrf_score: float = 0.0
    rerank_score: float | None = None

    def with_scores(
        self,
        *,
        dense_score: float | None = None,
        bm25_score: float | None = None,
        rrf_score: float | None = None,
        rerank_score: float | None = None,
    ) -> ChunkRecord:
        return replace(
            self,
            dense_score=self.dense_score if dense_score is None else dense_score,
            bm25_score=self.bm25_score if bm25_score is None else bm25_score,
            rrf_score=self.rrf_score if rrf_score is None else rrf_score,
            rerank_score=self.rerank_score if rerank_score is None else rerank_score,
        )


@dataclass(frozen=True, slots=True)
class IngestCounts:
    documents_seen: int = 0
    documents_indexed: int = 0
    documents_skipped: int = 0
    chunks_indexed: int = 0
    errors: tuple[str, ...] = ()

    def plus(self, other: IngestCounts) -> IngestCounts:
        return IngestCounts(
            documents_seen=self.documents_seen + other.documents_seen,
            documents_indexed=self.documents_indexed + other.documents_indexed,
            documents_skipped=self.documents_skipped + other.documents_skipped,
            chunks_indexed=self.chunks_indexed + other.chunks_indexed,
            errors=(*self.errors, *other.errors),
        )


@dataclass(frozen=True, slots=True)
class RunRecord:
    id: str
    source_type: SourceType
    status: RunStatus
    started_at: str
    finished_at: str | None
    documents_seen: int
    documents_indexed: int
    documents_skipped: int
    chunks_indexed: int
    errors: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class SourceCount:
    source_type: SourceType
    external_id: str
    label: str
    uri: str | None
    documents: int
    chunks: int
    last_ingested_at: str | None


@dataclass(frozen=True, slots=True)
class CorpusStats:
    documents: int
    chunks: int
    sources: tuple[SourceCount, ...]


@dataclass(frozen=True, slots=True)
class QueryAudit:
    query_hash: str
    filters: dict[str, str]
    retrieval_mode: str
    rerank_mode: str
    dense_hits: int
    lexical_hits: int
    fused_hits: int
    citations: int
    abstained: bool
    latency_ms: int


__all__ = [
    "ChunkRecord",
    "CorpusStats",
    "IngestCounts",
    "QueryAudit",
    "RerankMode",
    "RetrievalMode",
    "RunRecord",
    "RunStatus",
    "SearchFilter",
    "SourceCount",
    "SourceSpec",
    "SourceType",
]
