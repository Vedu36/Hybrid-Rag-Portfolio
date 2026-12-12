"""Visitor feedback retention.

Feedback is optional and never required for an answer to succeed. Postgres is
used when the hybrid RAG pool exists; otherwise a bounded in-process buffer keeps
local development and tests self-contained. Comments are stored as untrusted
text: they are length-capped, whitespace-normalized, and never logged.
"""

from __future__ import annotations

import asyncio
from collections import deque
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol
from uuid import uuid4

from psycopg import Connection
from psycopg_pool import ConnectionPool


@dataclass(frozen=True, slots=True)
class FeedbackEntry:
    id: str
    created_at: str
    rating: int
    helpful: bool
    reason: str | None
    comment: str | None
    trace_id: str | None
    conversation_id: str | None
    prompt_version: str


class FeedbackStoreError(RuntimeError):
    """A sanitized feedback storage failure."""


class FeedbackStore(Protocol):
    async def add(self, entry: FeedbackEntry) -> None: ...

    async def summary(self, *, recent_limit: int = 20) -> dict[str, Any]: ...


def new_entry(
    *,
    rating: int,
    reason: str | None,
    comment: str | None,
    trace_id: str | None,
    conversation_id: str | None,
    prompt_version: str,
) -> FeedbackEntry:
    return FeedbackEntry(
        id=str(uuid4()),
        created_at=datetime.now(UTC).isoformat(),
        rating=rating,
        helpful=rating >= 4,
        reason=reason,
        comment=comment,
        trace_id=trace_id,
        conversation_id=conversation_id,
        prompt_version=prompt_version,
    )


def _summarize(entries: list[FeedbackEntry]) -> dict[str, Any]:
    total = len(entries)
    ratings = [entry.rating for entry in entries]
    helpful = sum(1 for entry in entries if entry.helpful)
    by_reason: dict[str, int] = {}
    by_prompt: dict[str, int] = {}
    for entry in entries:
        if entry.reason:
            by_reason[entry.reason] = by_reason.get(entry.reason, 0) + 1
        by_prompt[entry.prompt_version] = by_prompt.get(entry.prompt_version, 0) + 1
    return {
        "total": total,
        "averageRating": round(sum(ratings) / total, 2) if total else None,
        "helpfulRate": round(helpful / total, 4) if total else None,
        "commentCount": sum(1 for entry in entries if entry.comment),
        "byReason": dict(sorted(by_reason.items())),
        "byPromptVersion": dict(sorted(by_prompt.items())),
        "recent": [
            {
                "id": entry.id,
                "createdAt": entry.created_at,
                "rating": entry.rating,
                "helpful": entry.helpful,
                "reason": entry.reason,
                "comment": entry.comment,
                "traceId": entry.trace_id,
            }
            for entry in reversed(entries)
        ],
    }


class InMemoryFeedbackStore:
    """Bounded local buffer used when Postgres is not configured."""

    def __init__(self, *, max_entries: int = 1000) -> None:
        self._entries: deque[FeedbackEntry] = deque(maxlen=max(10, max_entries))

    async def add(self, entry: FeedbackEntry) -> None:
        self._entries.append(entry)

    async def summary(self, *, recent_limit: int = 20) -> dict[str, Any]:
        entries = list(self._entries)
        summary = _summarize(entries)
        summary["recent"] = summary["recent"][: max(0, recent_limit)]
        return summary


class PostgresFeedbackStore:
    """Durable feedback sharing the RAG connection pool."""

    def __init__(self, pool: ConnectionPool[Connection[Any]]) -> None:
        self._pool = pool

    async def add(self, entry: FeedbackEntry) -> None:
        try:
            await asyncio.to_thread(self._insert, entry)
        except Exception as exc:
            raise FeedbackStoreError("Visitor feedback could not be stored.") from exc

    def _insert(self, entry: FeedbackEntry) -> None:
        with self._pool.connection() as conn:
            conn.execute(
                """
                insert into feedback (
                    id, created_at, rating, helpful, reason, comment,
                    trace_id, conversation_id, prompt_version
                ) values (%s, %s, %s, %s, %s, %s, %s, %s, %s)
                """,
                (
                    entry.id,
                    entry.created_at,
                    entry.rating,
                    entry.helpful,
                    entry.reason,
                    entry.comment,
                    entry.trace_id,
                    entry.conversation_id,
                    entry.prompt_version,
                ),
            )

    async def summary(self, *, recent_limit: int = 20) -> dict[str, Any]:
        try:
            return await asyncio.to_thread(self._summary, recent_limit)
        except Exception as exc:
            raise FeedbackStoreError("Visitor feedback could not be read.") from exc

    def _summary(self, recent_limit: int) -> dict[str, Any]:
        with self._pool.connection() as conn:
            aggregate = conn.execute(
                """
                select count(*), avg(rating),
                       avg(case when helpful then 1.0 else 0.0 end),
                       count(*) filter (where comment is not null)
                from feedback
                """
            ).fetchone()
            reasons = conn.execute(
                "select reason, count(*) from feedback where reason is not null group by reason"
            ).fetchall()
            prompts = conn.execute(
                "select prompt_version, count(*) from feedback group by prompt_version"
            ).fetchall()
            recent = conn.execute(
                """
                select id::text, created_at, rating, helpful, reason, comment, trace_id
                from feedback order by created_at desc limit %s
                """,
                (max(0, recent_limit),),
            ).fetchall()

        total = int(aggregate[0]) if aggregate else 0
        return {
            "total": total,
            "averageRating": round(float(aggregate[1]), 2)
            if aggregate and aggregate[1] is not None
            else None,
            "helpfulRate": round(float(aggregate[2]), 4)
            if aggregate and aggregate[2] is not None
            else None,
            "commentCount": int(aggregate[3]) if aggregate else 0,
            "byReason": {str(row[0]): int(row[1]) for row in reasons},
            "byPromptVersion": {str(row[0]): int(row[1]) for row in prompts},
            "recent": [
                {
                    "id": str(row[0]),
                    "createdAt": row[1].isoformat(),
                    "rating": int(row[2]),
                    "helpful": bool(row[3]),
                    "reason": row[4],
                    "comment": row[5],
                    "traceId": row[6],
                }
                for row in recent
            ],
        }


__all__ = [
    "FeedbackEntry",
    "FeedbackStore",
    "FeedbackStoreError",
    "InMemoryFeedbackStore",
    "PostgresFeedbackStore",
    "new_entry",
]
