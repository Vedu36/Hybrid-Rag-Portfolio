"""Postgres-backed durable memory sharing the RAG connection pool.

The agent never opens its own database pool. It reuses the pool owned by
``RagRepository`` so connection limits, pooler settings, and credentials stay in
one place. All methods are synchronous psycopg calls; :class:`MemoryManager`
callers reach them through ``asyncio.to_thread`` inside this adapter.
"""

from __future__ import annotations

import asyncio
import math
from collections.abc import Sequence
from typing import Any

from psycopg import Connection
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from portfolio_ai.agent.memory import MemoryItem, MemoryStorageError, MemoryStore
from portfolio_ai.agent.state import Tier


class MemoryRepositoryError(MemoryStorageError):
    """A sanitized durable-memory storage failure."""


def vector_literal(values: Sequence[float]) -> str:
    """Build a validated pgvector literal (psycopg has no adapter registered)."""
    if not values or len(values) > 4096:
        raise MemoryRepositoryError("The embedding vector is empty or too large.")
    cleaned: list[str] = []
    for value in values:
        try:
            number = float(value)
        except (TypeError, ValueError) as exc:
            raise MemoryRepositoryError("The embedding vector is not numeric.") from exc
        if not math.isfinite(number):
            raise MemoryRepositoryError("The embedding vector contains a non-finite value.")
        cleaned.append(f"{number:.7f}")
    return "[" + ",".join(cleaned) + "]"


_SELECT = """
    id::text,
    session_id::text,
    tier,
    kind,
    content,
    dedup_key,
    confidence,
    visibility,
    status,
    supersedes_id::text,
    created_at,
    updated_at
"""


def _item(row: dict[str, Any]) -> MemoryItem:
    return MemoryItem(
        id=str(row["id"]),
        session_id=str(row["session_id"]),
        tier=row["tier"],
        kind=str(row["kind"]),
        content=str(row["content"]),
        dedup_key=str(row["dedup_key"]),
        confidence=float(row["confidence"]),
        visibility=str(row["visibility"]),
        status=str(row["status"]),
        supersedes_id=str(row["supersedes_id"]) if row["supersedes_id"] else None,
        created_at=row["created_at"].isoformat(),
        updated_at=row["updated_at"].isoformat(),
    )


class PostgresMemoryStore(MemoryStore):
    """Sync SQL implementation wrapped in ``asyncio.to_thread`` at the edges."""

    def __init__(self, pool: ConnectionPool[Connection[Any]]) -> None:
        self._pool = pool

    async def ensure_session(self, session_id: str, *, kind: str) -> None:
        await asyncio.to_thread(self._ensure_session, session_id, kind)

    def _ensure_session(self, session_id: str, kind: str) -> None:
        try:
            with self._pool.connection() as conn:
                conn.execute(
                    """
                    insert into agent_sessions (id, kind) values (%s::uuid, %s)
                    on conflict (id) do update set last_seen_at = now()
                    """,
                    (session_id, kind),
                )
        except Exception as exc:
            raise MemoryRepositoryError("Could not register the agent session.") from exc

    async def find_by_key(self, session_id: str, dedup_key: str) -> MemoryItem | None:
        return await asyncio.to_thread(self._find_by_key, session_id, dedup_key)

    def _find_by_key(self, session_id: str, dedup_key: str) -> MemoryItem | None:
        try:
            with self._pool.connection() as conn:
                row = conn.execute(
                    f"""
                    select {_SELECT}
                    from agent_memory_items
                    where session_id = %s::uuid and dedup_key = %s
                    order by (status = 'active') desc, updated_at desc
                    limit 1
                    """,
                    (session_id, dedup_key),
                ).fetchone()
        except Exception as exc:
            raise MemoryRepositoryError("Could not read agent memory.") from exc
        return _item(row) if row else None

    async def insert(
        self,
        *,
        session_id: str,
        tier: Tier,
        kind: str,
        content: str,
        dedup_key: str,
        confidence: float,
        visibility: str,
        supersedes_id: str | None,
        embedding: Sequence[float],
        provenance: dict[str, object],
    ) -> MemoryItem:
        return await asyncio.to_thread(
            self._insert,
            session_id,
            tier,
            kind,
            content,
            dedup_key,
            confidence,
            visibility,
            supersedes_id,
            embedding,
            provenance,
        )

    def _insert(
        self,
        session_id: str,
        tier: Tier,
        kind: str,
        content: str,
        dedup_key: str,
        confidence: float,
        visibility: str,
        supersedes_id: str | None,
        embedding: Sequence[float],
        provenance: dict[str, object],
    ) -> MemoryItem:
        try:
            with self._pool.connection() as conn:
                row = conn.execute(
                    f"""
                    insert into agent_memory_items
                        (session_id, tier, kind, content, dedup_key, embedding,
                         confidence, visibility, supersedes_id, provenance)
                    values (%s::uuid, %s, %s, %s, %s, %s::vector, %s, %s, %s::uuid, %s)
                    returning {_SELECT}
                    """,
                    (
                        session_id,
                        tier,
                        kind,
                        content,
                        dedup_key,
                        vector_literal(embedding),
                        confidence,
                        visibility,
                        supersedes_id,
                        Jsonb(provenance),
                    ),
                ).fetchone()
        except Exception as exc:
            raise MemoryRepositoryError("Could not store agent memory.") from exc
        if not row:
            raise MemoryRepositoryError("The memory item was not returned after insert.")
        return _item(row)

    async def replace(
        self,
        *,
        session_id: str,
        previous_id: str,
        tier: Tier,
        kind: str,
        content: str,
        dedup_key: str,
        confidence: float,
        visibility: str,
        embedding: Sequence[float],
        provenance: dict[str, object],
    ) -> MemoryItem:
        return await asyncio.to_thread(
            self._replace,
            session_id,
            previous_id,
            tier,
            kind,
            content,
            dedup_key,
            confidence,
            visibility,
            embedding,
            provenance,
        )

    def _replace(
        self,
        session_id: str,
        previous_id: str,
        tier: Tier,
        kind: str,
        content: str,
        dedup_key: str,
        confidence: float,
        visibility: str,
        embedding: Sequence[float],
        provenance: dict[str, object],
    ) -> MemoryItem:
        literal = vector_literal(embedding)
        try:
            with self._pool.connection() as conn, conn.transaction():
                archived = conn.execute(
                    """
                    update agent_memory_items
                    set status = 'archived', updated_at = now()
                    where id = %s::uuid and session_id = %s::uuid and status = 'active'
                    returning id::text
                    """,
                    (previous_id, session_id),
                ).fetchone()
                if not archived:
                    raise MemoryRepositoryError("The superseded memory item is not active.")
                row = conn.execute(
                    f"""
                    insert into agent_memory_items
                        (session_id, tier, kind, content, dedup_key, embedding,
                         confidence, visibility, supersedes_id, provenance)
                    values (%s::uuid, %s, %s, %s, %s, %s::vector, %s, %s, %s::uuid, %s)
                    returning {_SELECT}
                    """,
                    (
                        session_id,
                        tier,
                        kind,
                        content,
                        dedup_key,
                        literal,
                        confidence,
                        visibility,
                        previous_id,
                        Jsonb(provenance),
                    ),
                ).fetchone()
        except MemoryRepositoryError:
            raise
        except Exception as exc:
            raise MemoryRepositoryError("Could not replace agent memory.") from exc
        if not row:
            raise MemoryRepositoryError("The replacement memory item was not returned.")
        return _item(row)

    async def search(
        self,
        *,
        session_id: str,
        embedding: Sequence[float],
        tier: Tier | None,
        limit: int,
        min_score: float,
        visibility: str,
    ) -> list[MemoryItem]:
        return await asyncio.to_thread(
            self._search, session_id, embedding, tier, limit, min_score, visibility
        )

    def _search(
        self,
        session_id: str,
        embedding: Sequence[float],
        tier: Tier | None,
        limit: int,
        min_score: float,
        visibility: str,
    ) -> list[MemoryItem]:
        literal = vector_literal(embedding)
        clause = "and tier = %s" if tier else ""
        params: list[object] = [literal, session_id, visibility]
        if tier:
            params.append(tier)
        params.extend([min_score, limit])
        try:
            with self._pool.connection() as conn:
                rows = conn.execute(
                    f"""
                    select * from (
                        select {_SELECT},
                               1 - (embedding <=> %s::vector) as score
                        from agent_memory_items
                        where status = 'active'
                          and embedding is not null
                          and session_id = %s::uuid
                          and visibility = %s
                          {clause}
                    ) ranked
                    where score >= %s
                    order by score desc
                    limit %s
                    """,
                    tuple(params),
                ).fetchall()
        except Exception as exc:
            raise MemoryRepositoryError("Could not search agent memory.") from exc
        return [_item(row) for row in rows]

    async def list_items(
        self,
        *,
        session_id: str,
        tier: Tier | None,
        status: str,
        limit: int,
    ) -> list[MemoryItem]:
        return await asyncio.to_thread(self._list, session_id, tier, status, limit)

    def _list(
        self,
        session_id: str,
        tier: Tier | None,
        status: str,
        limit: int,
    ) -> list[MemoryItem]:
        clause = "and tier = %s" if tier else ""
        params: list[object] = [session_id, status]
        if tier:
            params.append(tier)
        params.append(limit)
        try:
            with self._pool.connection() as conn:
                rows = conn.execute(
                    f"""
                    select {_SELECT}
                    from agent_memory_items
                    where session_id = %s::uuid and status = %s {clause}
                    order by updated_at desc
                    limit %s
                    """,
                    tuple(params),
                ).fetchall()
        except Exception as exc:
            raise MemoryRepositoryError("Could not list agent memory.") from exc
        return [_item(row) for row in rows]

    async def get(self, session_id: str, item_id: str) -> MemoryItem | None:
        return await asyncio.to_thread(self._get, session_id, item_id)

    def _get(self, session_id: str, item_id: str) -> MemoryItem | None:
        try:
            with self._pool.connection() as conn:
                row = conn.execute(
                    f"""
                    select {_SELECT}
                    from agent_memory_items
                    where id = %s::uuid and session_id = %s::uuid
                    """,
                    (item_id, session_id),
                ).fetchone()
        except Exception as exc:
            raise MemoryRepositoryError("Could not read agent memory.") from exc
        return _item(row) if row else None

    async def update(
        self,
        *,
        session_id: str,
        item_id: str,
        content: str,
        confidence: float,
        embedding: Sequence[float],
    ) -> MemoryItem | None:
        return await asyncio.to_thread(
            self._update, session_id, item_id, content, confidence, embedding
        )

    def _update(
        self,
        session_id: str,
        item_id: str,
        content: str,
        confidence: float,
        embedding: Sequence[float],
    ) -> MemoryItem | None:
        try:
            with self._pool.connection() as conn:
                row = conn.execute(
                    f"""
                    update agent_memory_items
                    set content = %s,
                        confidence = %s,
                        embedding = %s::vector,
                        updated_at = now()
                    where id = %s::uuid and session_id = %s::uuid and status = 'active'
                    returning {_SELECT}
                    """,
                    (
                        content,
                        confidence,
                        vector_literal(embedding),
                        item_id,
                        session_id,
                    ),
                ).fetchone()
        except Exception as exc:
            raise MemoryRepositoryError("Could not update agent memory.") from exc
        return _item(row) if row else None

    async def delete(self, session_id: str, item_id: str) -> bool:
        return await asyncio.to_thread(self._delete, session_id, item_id)

    def _delete(self, session_id: str, item_id: str) -> bool:
        try:
            with self._pool.connection() as conn:
                row = conn.execute(
                    """
                    update agent_memory_items
                    set status = 'deleted', updated_at = now()
                    where id = %s::uuid and session_id = %s::uuid and status != 'deleted'
                    returning id::text
                    """,
                    (item_id, session_id),
                ).fetchone()
        except Exception as exc:
            raise MemoryRepositoryError("Could not delete agent memory.") from exc
        return row is not None

    async def audit(
        self,
        *,
        session_id: str,
        action: str,
        decision: str,
        target: str | None,
        outcome: str,
        detail: dict[str, object],
    ) -> None:
        await asyncio.to_thread(self._audit, session_id, action, decision, target, outcome, detail)

    def _audit(
        self,
        session_id: str,
        action: str,
        decision: str,
        target: str | None,
        outcome: str,
        detail: dict[str, object],
    ) -> None:
        try:
            with self._pool.connection() as conn:
                conn.execute(
                    """
                    insert into agent_audit
                        (session_id, action, decision, target, outcome, detail)
                    values (%s::uuid, %s, %s, %s, %s, %s)
                    """,
                    (session_id, action, decision, target, outcome, Jsonb(detail)),
                )
        except Exception as exc:
            raise MemoryRepositoryError("Could not record the agent audit entry.") from exc


__all__ = ["MemoryRepositoryError", "PostgresMemoryStore", "vector_literal"]
