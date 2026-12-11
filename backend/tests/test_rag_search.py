"""Fusion and abstention tests with in-memory fakes."""

from __future__ import annotations

from typing import cast

import pytest

from portfolio_ai.config import Settings
from portfolio_ai.rag.assist import GroqClient, ListwiseReranker, QueryRewriter
from portfolio_ai.rag.models import ChunkRecord, SearchFilter
from portfolio_ai.rag.repository import RagRepository, RagRepositoryError
from portfolio_ai.rag.search import HybridRetriever, RetrievalError


def _record(identifier: str, *, dense: float | None = None) -> ChunkRecord:
    return ChunkRecord(
        id=identifier,
        document_id=f"doc-{identifier}",
        document_external_id=f"github:{identifier}",
        title=identifier,
        document_title=identifier,
        source_type="github",
        source_label="GitHub",
        uri=None,
        kind="github_repo",
        content=f"{identifier} content about retrieval",
        metadata={},
        token_count=5,
        dense_score=dense,
    )


class FakeEmbeddings:
    model = "fake"
    dimensions = 384

    def embed_documents(self, texts: list[str]) -> list[list[float]]:
        return [[0.0] * 384 for _ in texts]

    def embed_query(self, text: str) -> list[float]:
        return [0.0] * 384


class FakeRepository:
    def __init__(self, *, dense_fail: bool = False, lexical_fail: bool = False) -> None:
        self.dense_fail = dense_fail
        self.lexical_fail = lexical_fail

    def dense_search(
        self, vector: list[float], filters: SearchFilter, *, limit: int
    ) -> list[ChunkRecord]:
        if self.dense_fail:
            raise RagRepositoryError("dense down")
        return [_record("a", dense=0.91), _record("b", dense=0.55)][:limit]

    def lexical_rows(
        self, terms: list[str], filters: SearchFilter, *, limit: int = 20_000
    ) -> tuple[list[dict[str, object]], int, float]:
        if self.lexical_fail:
            raise RagRepositoryError("lexical down")
        return (
            [
                {
                    "chunk_id": "b",
                    "term": "rag",
                    "term_freq": 2,
                    "doc_length": 5,
                    "document_frequency": 3,
                },
                {
                    "chunk_id": "c",
                    "term": "rag",
                    "term_freq": 1,
                    "doc_length": 5,
                    "document_frequency": 3,
                },
            ],
            3,
            5.0,
        )

    def chunks_by_ids(
        self, ids: list[str], filters: SearchFilter | None = None
    ) -> list[ChunkRecord]:
        return [_record("b"), _record("c")][: len(ids)]


def _retriever(settings: Settings, repository: FakeRepository) -> HybridRetriever:
    groq = GroqClient(settings)
    return HybridRetriever(
        cast(RagRepository, repository),
        FakeEmbeddings(),
        QueryRewriter(groq, enabled=False),
        ListwiseReranker(groq, enabled=False),
        settings,
    )


async def test_reciprocal_rank_fusion_merges_dense_and_lexical() -> None:
    settings = Settings(rag_dense_min_score=0.1, rag_bm25_min_score=0.1, rag_context_chunks=3)
    result = await _retriever(settings, FakeRepository()).search(
        "rag retrieval",
        filters=SearchFilter(),
        limit=3,
    )
    assert result.retrieval_mode == "hybrid"
    assert result.rerank_mode == "rrf"
    assert [hit.id for hit in result.hits] == ["b", "a", "c"]
    assert result.hits[0].dense_score is not None
    assert result.hits[0].bm25_score is not None
    assert result.abstained is False


async def test_low_scores_abstain() -> None:
    settings = Settings(rag_dense_min_score=0.95, rag_bm25_min_score=100.0)
    result = await _retriever(settings, FakeRepository()).search(
        "rag retrieval",
        filters=SearchFilter(),
        limit=3,
    )
    assert result.abstained


async def test_lexical_only_when_dense_fails() -> None:
    settings = Settings(rag_dense_min_score=0.2, rag_bm25_min_score=0.1)
    result = await _retriever(settings, FakeRepository(dense_fail=True)).search(
        "rag",
        filters=SearchFilter(),
        limit=3,
    )
    assert result.retrieval_mode == "lexical"
    assert [hit.id for hit in result.hits] == ["b", "c"]


async def test_both_paths_failing_raises() -> None:
    settings = Settings()
    with pytest.raises(RetrievalError):
        await _retriever(
            settings,
            FakeRepository(dense_fail=True, lexical_fail=True),
        ).search("rag", filters=SearchFilter(), limit=3)
