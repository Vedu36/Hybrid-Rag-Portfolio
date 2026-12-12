"""Visitor feedback validation, retention, and aggregate inspection."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path
from typing import Any, cast

import pytest
from fastapi.testclient import TestClient

from portfolio_ai.config import Settings
from portfolio_ai.feedback import (
    FeedbackStoreError,
    InMemoryFeedbackStore,
    PostgresFeedbackStore,
    new_entry,
)
from portfolio_ai.main import create_app

TOKEN = "feedback-token"
CONTENT_FILE = Path(__file__).resolve().parents[1] / "content" / "portfolio.json"


def _client(**overrides: object) -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,
        service_token=TOKEN,
        content_file=CONTENT_FILE,
        supabase_db_url=None,
        cache_backend="memory",
        **overrides,
    )
    with TestClient(create_app(settings)) as client:
        yield client


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    yield from _client()


def _auth() -> dict[str, str]:
    return {"X-Service-Token": TOKEN}


def test_feedback_requires_the_service_token(client: TestClient) -> None:
    response = client.post("/v1/feedback", json={"rating": 5})
    assert response.status_code == 401


def test_feedback_is_stored_and_summarized(client: TestClient) -> None:
    submitted = client.post(
        "/v1/feedback",
        headers=_auth(),
        json={
            "rating": 5,
            "reason": "inaccurate",
            "comment": "  Very   useful\nanswer. ",
            "traceId": "a" * 32,
            "conversationId": "visitor-1",
        },
    )
    assert submitted.status_code == 201
    assert submitted.json()["accepted"] is True

    summary = client.get("/v1/feedback/summary", headers=_auth())
    assert summary.status_code == 200
    payload = summary.json()
    assert payload["total"] == 1
    assert payload["averageRating"] == 5.0
    assert payload["helpfulRate"] == 1.0
    assert payload["commentCount"] == 1
    assert payload["byReason"] == {"inaccurate": 1}
    assert payload["byPromptVersion"] == {"v1": 1}
    assert payload["recent"][0]["comment"] == "Very useful answer."
    assert payload["recent"][0]["traceId"] == "a" * 32


def test_feedback_rejects_unknown_fields_and_bad_trace_ids(client: TestClient) -> None:
    extra = client.post(
        "/v1/feedback",
        headers=_auth(),
        json={"rating": 3, "visitorEmail": "someone@example.com"},
    )
    assert extra.status_code == 422

    bad_trace = client.post(
        "/v1/feedback",
        headers=_auth(),
        json={"rating": 3, "traceId": "not-a-trace"},
    )
    assert bad_trace.status_code == 422

    too_long = client.post(
        "/v1/feedback",
        headers=_auth(),
        json={"rating": 3, "comment": "x" * 501},
    )
    assert too_long.status_code == 422


def test_feedback_can_be_disabled() -> None:
    settings = Settings(
        _env_file=None,
        service_token=TOKEN,
        content_file=CONTENT_FILE,
        supabase_db_url=None,
        cache_backend="memory",
        feedback_enabled=False,
    )
    with TestClient(create_app(settings)) as client:
        response = client.post(
            "/v1/feedback",
            headers={"X-Service-Token": TOKEN},
            json={"rating": 4},
        )
        assert response.status_code == 503


async def test_in_memory_feedback_summary_respects_recent_limit() -> None:
    store = InMemoryFeedbackStore(max_entries=10)
    for rating in (1, 3, 5):
        await store.add(
            new_entry(
                rating=rating,
                reason=None,
                comment=None,
                trace_id=None,
                conversation_id=None,
                prompt_version="v1",
            )
        )
    summary = await store.summary(recent_limit=2)
    assert summary["total"] == 3
    assert len(summary["recent"]) == 2
    # Newest first.
    assert summary["recent"][0]["rating"] == 5


async def test_postgres_feedback_failure_is_sanitized() -> None:
    class ClosedPool:
        def connection(self) -> Any:
            raise RuntimeError("password=hunter2 connect refused")

    store = PostgresFeedbackStore(cast(Any, ClosedPool()))

    with pytest.raises(FeedbackStoreError) as excinfo:
        await store.add(
            new_entry(
                rating=3,
                reason=None,
                comment=None,
                trace_id=None,
                conversation_id=None,
                prompt_version="v1",
            )
        )

    assert "hunter2" not in str(excinfo.value)
    assert "could not be stored" in str(excinfo.value)
