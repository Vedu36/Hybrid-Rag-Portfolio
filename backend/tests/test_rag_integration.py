"""End-to-end Postgres tests. Skipped unless RAG_TEST_DATABASE_URL is set.

Run against the local pgvector container:
  RAG_TEST_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:55432/portfolio
"""

from __future__ import annotations

import hashlib
import math
import os
from collections.abc import Sequence
from pathlib import Path
from typing import cast

import psycopg
import pytest

from portfolio_ai.config import Settings
from portfolio_ai.llm import LlmGateway
from portfolio_ai.rag.embeddings import EmbeddingProvider
from portfolio_ai.rag.models import SourceSpec
from portfolio_ai.rag.repository import RagRepository
from portfolio_ai.rag.service import RagService
from portfolio_ai.rag.text import TextBlock, build_document, tokenize

URL = os.environ.get("RAG_TEST_DATABASE_URL")
MIGRATION = Path(__file__).resolve().parents[1] / "migrations" / "0001_rag_schema.sql"

pytestmark = pytest.mark.skipif(
    not URL,
    reason="Set RAG_TEST_DATABASE_URL to run the Postgres integration suite.",
)


class HashEmbeddings:
    """Deterministic bag-of-tokens vectors for fast SQL/integration tests."""

    model = "hash-test"
    dimensions = 384

    def _vector(self, text: str) -> list[float]:
        values = [0.0] * self.dimensions
        for token in tokenize(text):
            digest = hashlib.sha256(token.encode()).digest()
            index = int.from_bytes(digest[:4], "big") % self.dimensions
            values[index] += 1.0
        norm = math.sqrt(sum(value * value for value in values))
        if norm == 0:
            return values
        return [value / norm for value in values]

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [self._vector(text) for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self._vector(text)


class FakeGateway:
    async def complete(self, messages: Sequence[dict[str, str]]) -> str:
        assert messages
        return "The SQL RAG chatbot repository combines retrieval with SQL [1]."


def _apply_schema() -> None:
    assert URL
    script = MIGRATION.read_text(encoding="utf-8")
    with psycopg.connect(URL, autocommit=True) as conn:
        for statement in script.split(";"):
            if statement.strip():
                conn.execute(statement)


@pytest.fixture
def repository() -> RagRepository:
    _apply_schema()
    repo = RagRepository(cast(str, URL), min_size=1, max_size=2)
    repo.open()
    yield repo
    with psycopg.connect(cast(str, URL), autocommit=True) as conn:
        conn.execute("delete from rag_sources where external_id like 'itest:%'")
    repo.close()


@pytest.fixture
def service(repository: RagRepository) -> RagService:
    settings = Settings(
        _env_file=None,
        supabase_db_url=URL,
        rag_enabled=True,
        rag_dense_min_score=0.3,
        rag_bm25_min_score=1.0,
        rag_context_chunks=3,
        embedding_dimensions=384,
        groq_api_key=None,
    )
    rag = RagService(
        settings,
        repository=repository,
        embeddings=cast(EmbeddingProvider, HashEmbeddings()),
    )
    return rag


def _documents():
    sql_doc = build_document(
        external_id="github:SQL_RAG_ChatBot",
        title="SQL_RAG_ChatBot",
        uri="https://github.com/demo/SQL_RAG_ChatBot",
        blocks=[
            TextBlock(
                heading="Overview",
                text="A SQL retrieval augmented generation chatbot with pgvector and BM25.",
                metadata={"repo": "SQL_RAG_ChatBot"},
            )
        ],
        kind="github_repo",
        metadata={"repo": "SQL_RAG_ChatBot"},
        max_chars=500,
        overlap_chars=0,
    )
    gan_doc = build_document(
        external_id="github:Super-Resolution-Using-GAN",
        title="Super-Resolution-Using-GAN",
        uri="https://github.com/demo/Super-Resolution-Using-GAN",
        blocks=[
            TextBlock(
                heading="Overview",
                text="A generative adversarial network for image super resolution.",
                metadata={"repo": "Super-Resolution-Using-GAN"},
            )
        ],
        kind="github_repo",
        metadata={"repo": "Super-Resolution-Using-GAN"},
        max_chars=500,
        overlap_chars=0,
    )
    assert sql_doc is not None and gan_doc is not None
    return [sql_doc, gan_doc]


async def test_upsert_dedup_hybrid_search_answer_and_status(service: RagService) -> None:
    repository = service._repository  # test seam
    source_id = repository.ensure_source(
        SourceSpec(
            source_type="github",
            external_id="itest:corpus",
            label="Integration corpus",
        )
    )
    embeddings = HashEmbeddings()
    for document in _documents():
        vectors = embeddings.embed_documents([chunk.content for chunk in document.chunks])
        status, count = repository.upsert_document(source_id, document, vectors)
        assert status == "indexed"
        assert count == len(document.chunks)
        assert repository.upsert_document(source_id, document, vectors)[0] == "skipped"

    corpus = repository.corpus_stats()
    assert corpus.documents >= 2
    assert corpus.chunks >= 2

    search = await service.search("SQL retrieval chatbot with pgvector", limit=3)
    assert search.retrieval_mode == "hybrid"
    assert search.hits
    assert search.hits[0].document_external_id == "github:SQL_RAG_ChatBot"
    assert search.hits[0].dense_score is not None
    assert search.hits[0].bm25_score is not None

    answer = await service.answer(
        "Which repository is the SQL RAG chatbot?",
        gateway=cast(LlmGateway, FakeGateway()),
    )
    assert not answer.abstained
    assert len(answer.citations) == 1
    assert answer.citations[0].document_title == "SQL_RAG_ChatBot"

    unrelated = await service.search("quantum pottery glazing", limit=3)
    assert unrelated.abstained

    status = await service.status()
    assert status.configured
    assert status.reachable
    assert any(source.external_id == "itest:corpus" for source in status.sources)


async def test_document_dedup_by_content_hash(service: RagService) -> None:
    repository = service._repository
    source_id = repository.ensure_source(
        SourceSpec(source_type="github", external_id="itest:dedup", label="Dedup")
    )
    first = _documents()[0]
    embeddings = HashEmbeddings()
    assert (
        repository.upsert_document(
            source_id,
            first,
            embeddings.embed_documents([chunk.content for chunk in first.chunks]),
        )[0]
        == "indexed"
    )
    # Rebuild identical text to isolate the content-hash uniqueness rule.
    duplicate = build_document(
        external_id="github:SQL_RAG_ChatBot-copy",
        title="SQL_RAG_ChatBot",
        uri=None,
        blocks=[
            TextBlock(
                heading="Overview",
                text="A SQL retrieval augmented generation chatbot with pgvector and BM25.",
            )
        ],
        kind="github_repo",
        metadata={"repo": "SQL_RAG_ChatBot"},
        max_chars=500,
        overlap_chars=0,
    )
    assert duplicate is not None
    result = repository.upsert_document(
        source_id,
        duplicate,
        embeddings.embed_documents([chunk.content for chunk in duplicate.chunks]),
    )
    assert result[0] == "skipped"
