"""Postgres feedback integration tests. Skipped unless RAG_TEST_DATABASE_URL is set.

Run against the local pgvector container:
  RAG_TEST_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:55432/portfolio

The fixture creates only the ``feedback`` table and cleans up its own marker
rows, so it does not depend on the full RAG schema or on an empty database.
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

from portfolio_ai.feedback import FeedbackEntry, PostgresFeedbackStore, new_entry

URL = os.environ.get("RAG_TEST_DATABASE_URL")
MIGRATION = Path(__file__).resolve().parents[1] / "migrations" / "0003_feedback.sql"
MARKER = "itest:feedback"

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
        conn.execute("delete from feedback where conversation_id = %s", (MARKER,))


@pytest.fixture
def store() -> Iterator[PostgresFeedbackStore]:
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
        yield PostgresFeedbackStore(cast(ConnectionPool[Connection[Any]], pool))
    finally:
        _cleanup()
        pool.close()


async def _add(
    store: PostgresFeedbackStore,
    *,
    rating: int,
    reason: str | None = None,
    comment: str | None = None,
    prompt_version: str = "v1",
) -> FeedbackEntry:
    entry = new_entry(
        rating=rating,
        reason=reason,
        comment=comment,
        trace_id="b" * 32,
        conversation_id=MARKER,
        prompt_version=prompt_version,
    )
    await store.add(entry)
    return entry


async def test_feedback_round_trip_through_postgres(store: PostgresFeedbackStore) -> None:
    first = await _add(store, rating=5, reason="inaccurate", comment="Useful context")
    second = await _add(store, rating=2, reason="slow", prompt_version="v2")

    summary = await store.summary(recent_limit=5)

    assert summary["total"] >= 2
    assert summary["byReason"]["inaccurate"] >= 1
    assert summary["byReason"]["slow"] >= 1
    assert summary["byPromptVersion"]["v2"] >= 1
    assert summary["commentCount"] >= 1

    recent_ids = [row["id"] for row in summary["recent"]]
    assert first.id in recent_ids
    assert second.id in recent_ids

    row = next(item for item in summary["recent"] if item["id"] == first.id)
    assert row["rating"] == 5
    assert row["helpful"] is True
    assert row["reason"] == "inaccurate"
    assert row["comment"] == "Useful context"
    assert row["traceId"] == "b" * 32
    assert isinstance(row["createdAt"], str)


async def test_recent_limit_zero_returns_no_rows(store: PostgresFeedbackStore) -> None:
    await _add(store, rating=4)
    summary = await store.summary(recent_limit=0)
    assert summary["recent"] == []
    assert summary["total"] >= 1
