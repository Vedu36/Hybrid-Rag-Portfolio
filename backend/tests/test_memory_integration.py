"""Postgres agent-memory integration tests. Skipped unless RAG_TEST_DATABASE_URL is set.

Run against the local pgvector container:

    RAG_TEST_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:55432/portfolio \
    uv run pytest tests/test_memory_integration.py

The fixture applies only migration 0002_agent_memory.sql and cleans up its own
marker sessions, so it does not depend on the full RAG schema or an empty
database.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import psycopg
import pytest
from psycopg import Connection
from psycopg_pool import ConnectionPool

from portfolio_ai.agent.memory import MemoryItem
from portfolio_ai.agent.repository import PostgresMemoryStore

URL = os.environ.get("RAG_TEST_DATABASE_URL")
MIGRATION = (
    Path(__file__).resolve().parents[1] / "migrations" / "0002_agent_memory.sql"
)
MARKER_SESSION = "11111111-1111-1111-1111-111111111111"

pytestmark = pytest.mark.skipif(
    not URL,
    reason="Set RAG_TEST_DATABASE_URL to run the Postgres integration suite.",
)


def _apply_schema() -> None:
    assert URL
    script = MIGRATION.read_text(encoding="utf-8")
    with psycopg.connect(URL, autocommit=True) as conn:
        for statement in script.split(";"):
            if statement.strip():
                conn.execute(statement)


def _cleanup() -> None:
    with psycopg.connect(cast(str, URL), autocommit=True) as conn:
        conn.execute(
            "delete from agent_memory_items where session_id = %s::uuid",
            (MARKER_SESSION,),
        )
        conn.execute(
            "delete from agent_sessions where id = %s::uuid", (MARKER_SESSION,)
        )


@pytest.fixture
def store() -> Iterator[PostgresMemoryStore]:
    _apply_schema()
    _cleanup()
    pool = ConnectionPool(
        conninfo=cast(str, URL),
        min_size=1,
        max_size=2,
        open=False,
    )
    pool.open(wait=True)
    try:
        yield PostgresMemoryStore(cast(ConnectionPool[Connection[Any]], pool))
    finally:
        _cleanup()
        pool.close()


def _item(
    store: PostgresMemoryStore,
    *,
    tier: str = "semantic",
    kind: str = "fact",
    content: str,
    dedup_key: str,
    confidence: float = 0.6,
    visibility: str = "visitor",
) -> MemoryItem:
    import asyncio

    from portfolio_ai.agent.embeddings import EmbeddingProvider

    class HashEmbeddings(EmbeddingProvider):
        model = "hash-test"
        dimensions = 384

        def _vector(self, text: str) -> list[float]:
            import hashlib
            import math

            values = [0.0] * self.dimensions
            for token in text.split():
                digest = hashlib.sha256(token.encode()).digest()
                index = int.from_bytes(digest[:4], "big") % self.dimensions
                values[index] += 1.0
            norm = math.sqrt(sum(value * value for value in values))
            return [value / norm for value in values] if norm else values

        def embed_documents(self, texts: list[str]) -> list[list[float]]:
            return [self._vector(t) for t in texts]

        def embed_query(self, text: str) -> list[float]:
            return self.embed_documents([text])[0]

    embedding = HashEmbeddings().embed_query(content)
    return asyncio.run(
        store.insert(
            session_id=MARKER_SESSION,
            tier=tier,  # type: ignore[arg-type]
            kind=kind,
            content=content,
            dedup_key=dedup_key,
            confidence=confidence,
            visibility=visibility,
            supersedes_id=None,
            embedding=embedding,
            provenance={"source": "integration-test"},
        )
    )


async def test_memory_crud_and_dedup_through_postgres(store: PostgresMemoryStore) -> None:
    first = await store.insert(
        session_id=MARKER_SESSION,
        tier="semantic",
        kind="name",
        content="name: Ada",
        dedup_key="profile:name",
        confidence=0.4,
        visibility="visitor",
        supersedes_id=None,
        embedding=[0.1] * 384,
        provenance={"source": "integration-test"},
    )
    second = await store.insert(
        session_id=MARKER_SESSION,
        tier="semantic",
        kind="name",
        content="name: Ada",
        dedup_key="profile:name",
        confidence=0.9,
        visibility="visitor",
        supersedes_id=None,
        embedding=[0.1] * 384,
        provenance={"source": "integration-test"},
    )

    assert second.id == first.id
    assert second.confidence == 0.9

    found = await store.find_by_key(MARKER_SESSION, "profile:name")
    assert found is not None
    assert found.content == "name: Ada"
    assert found.confidence == 0.9


async def test_memory_session_isolation_through_postgres(store: PostgresMemoryStore) -> None:
    await _item(store, content="name: Ada", dedup_key="profile:name")
    other = "22222222-2222-2222-2222-222222222222"
    found = await store.find_by_key(other, "profile:name")
    assert found is None

    items = await store.list_items(MARKER_SESSION, tier=None, status="active", limit=50)
    assert len(items) == 1
    other_items = await store.list_items(other, tier=None, status="active", limit=50)
    assert other_items == []


async def test_memory_soft_delete_is_idempotent_through_postgres(
    store: PostgresMemoryStore,
) -> None:
    item = await _item(store, content="name: Ada", dedup_key="profile:name")
    deleted = await store.delete(MARKER_SESSION, item.id)
    assert deleted is True
    deleted_again = await store.delete(MARKER_SESSION, item.id)
    assert deleted_again is False

    active = await store.list_items(MARKER_SESSION, tier=None, status="active", limit=50)
    assert active == []


async def test_memory_semantic_search_filters_by_score_through_postgres(
    store: PostgresMemoryStore,
) -> None:
    await _item(
        store,
        content="python async programming",
        dedup_key="fact:python-async",
        confidence=0.8,
    )
    await _item(
        store,
        content="coffee brewing temperature",
        dedup_key="fact:coffee",
        confidence=0.8,
    )

    # Embedding dimension is 384; use a zero vector so cosine score is 0 for all,
    # which is below any positive min_score and returns nothing.
    results = await store.search(
        session_id=MARKER_SESSION,
        embedding=[0.0] * 384,
        tier=None,
        limit=10,
        min_score=0.5,
        visibility="visitor",
    )
    assert results == []


async def test_memory_audit_is_recorded_through_postgres(store: PostgresMemoryStore) -> None:
    item = await _item(store, content="name: Ada", dedup_key="profile:name")
    await store.delete(MARKER_SESSION, item.id)

    # The audit table should contain at least one row for this session.
    import asyncio

    async def _count_audit() -> int:
        with store._pool.connection() as conn:
            row = conn.execute(
                "select count(*) from agent_audit where session_id = %s::uuid",
                (MARKER_SESSION,),
            ).fetchone()
        return int(row[0]) if row else 0

    assert await asyncio.to_thread(_count_audit) >= 1


__all__ = ["store"]
