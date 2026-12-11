"""Hybrid dense + BM25 retrieval with Reciprocal Rank Fusion and reranking."""

from __future__ import annotations

import asyncio
import logging
import time
from collections.abc import Sequence
from dataclasses import dataclass

from portfolio_ai.config import Settings
from portfolio_ai.rag.assist import ListwiseReranker, QueryRewriter
from portfolio_ai.rag.bm25 import TermStat, bm25_scores
from portfolio_ai.rag.embeddings import EmbeddingError, EmbeddingProvider
from portfolio_ai.rag.models import ChunkRecord, RerankMode, RetrievalMode, SearchFilter
from portfolio_ai.rag.repository import RagRepository, RagRepositoryError
from portfolio_ai.rag.text import query_terms

logger = logging.getLogger(__name__)


class RetrievalError(RuntimeError):
    """Raised when neither dense nor lexical retrieval can run."""


@dataclass(frozen=True, slots=True)
class HybridResult:
    original_query: str
    rewritten_query: str
    retrieval_mode: RetrievalMode
    rerank_mode: RerankMode
    hits: tuple[ChunkRecord, ...]
    dense_hits: int
    lexical_hits: int
    fused_hits: int
    dense_score: float
    bm25_score: float
    abstained: bool
    latency_ms: int


class HybridRetriever:
    def __init__(
        self,
        repository: RagRepository,
        embeddings: EmbeddingProvider,
        rewriter: QueryRewriter,
        reranker: ListwiseReranker,
        settings: Settings,
    ) -> None:
        self._repository = repository
        self._embeddings = embeddings
        self._rewriter = rewriter
        self._reranker = reranker
        self._settings = settings

    async def search(
        self,
        query: str,
        *,
        filters: SearchFilter,
        limit: int,
        history: Sequence[tuple[str, str]] = (),
    ) -> HybridResult:
        started = time.perf_counter()
        rewritten = await self._rewriter.rewrite(query, history)

        dense_records: list[ChunkRecord] = []
        dense_failed = False
        try:
            vector = await asyncio.to_thread(self._embeddings.embed_query, rewritten)
            dense_records = await asyncio.to_thread(
                self._repository.dense_search,
                vector,
                filters,
                limit=self._settings.rag_dense_candidates,
            )
        except (EmbeddingError, RagRepositoryError):
            dense_failed = True
            logger.warning("Dense retrieval was unavailable; continuing with BM25.")

        terms = _query_terms(rewritten)
        lexical_failed = False
        bm25_ranked: list[tuple[str, float]] = []
        try:
            rows, n_docs, avg_length = await asyncio.to_thread(
                self._repository.lexical_rows,
                terms,
                filters,
            )
            stats = [
                TermStat(
                    chunk_id=str(row["chunk_id"]),
                    term=str(row["term"]),
                    term_freq=int(row["term_freq"]),
                    doc_length=int(row["doc_length"]),
                    document_frequency=int(row["document_frequency"]),
                )
                for row in rows
            ]
            bm25_ranked = bm25_scores(
                terms,
                stats,
                n_docs=n_docs,
                avg_length=avg_length,
                k1=self._settings.rag_bm25_k1,
                b=self._settings.rag_bm25_b,
            )[: self._settings.rag_lexical_candidates]
        except RagRepositoryError:
            lexical_failed = True
            logger.warning("Lexical retrieval was unavailable.")

        if dense_failed and lexical_failed:
            raise RetrievalError("Hybrid retrieval is unavailable.")

        bm25_ids = [chunk_id for chunk_id, _ in bm25_ranked]
        if bm25_ids:
            try:
                bm25_records = await asyncio.to_thread(
                    self._repository.chunks_by_ids,
                    bm25_ids,
                    filters,
                )
            except RagRepositoryError:
                bm25_records = []
            bm25_by_id = {record.id: record for record in bm25_records}
        else:
            bm25_by_id = {}

        fused: dict[str, ChunkRecord] = {}
        rrf_scores: dict[str, float] = {}
        rrf_k = self._settings.rag_rrf_k
        for rank, record in enumerate(dense_records, start=1):
            fused[record.id] = record
            rrf_scores[record.id] = rrf_scores.get(record.id, 0.0) + 1.0 / (rrf_k + rank)
        for rank, (chunk_id, score) in enumerate(bm25_ranked, start=1):
            bm25_record = bm25_by_id.get(chunk_id)
            if bm25_record is None:
                continue
            existing = fused.get(chunk_id)
            fused[chunk_id] = (existing or bm25_record).with_scores(bm25_score=score)
            rrf_scores[chunk_id] = rrf_scores.get(chunk_id, 0.0) + 1.0 / (rrf_k + rank)

        fused_records = [
            fused[chunk_id].with_scores(rrf_score=round(score, 6))
            for chunk_id, score in sorted(rrf_scores.items(), key=lambda item: (-item[1], item[0]))
            if chunk_id in fused
        ]

        rerank_input = fused_records[: self._settings.rag_rerank_candidates]
        reranked, rerank_mode = await self._reranker.rerank(rewritten, rerank_input)
        hits = tuple(reranked[:limit])

        dense_score = max(
            (record.dense_score for record in fused_records if record.dense_score is not None),
            default=0.0,
        )
        bm25_score = max(
            (record.bm25_score for record in fused_records if record.bm25_score is not None),
            default=0.0,
        )
        abstained = not hits or (
            dense_score < self._settings.rag_dense_min_score
            and bm25_score < self._settings.rag_bm25_min_score
        )
        latency_ms = round((time.perf_counter() - started) * 1000)
        return HybridResult(
            original_query=query,
            rewritten_query=rewritten,
            retrieval_mode="lexical" if dense_failed else "hybrid",
            rerank_mode=rerank_mode,
            hits=hits,
            dense_hits=len(dense_records),
            lexical_hits=len(bm25_ranked),
            fused_hits=len(fused_records),
            dense_score=round(dense_score, 6),
            bm25_score=round(bm25_score, 6),
            abstained=abstained,
            latency_ms=latency_ms,
        )


def _query_terms(value: str) -> list[str]:
    return query_terms(value)


__all__ = ["HybridResult", "HybridRetriever", "RetrievalError"]
