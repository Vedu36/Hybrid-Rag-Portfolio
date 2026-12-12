"""Trace redaction, bounded storage, live feed, and Langfuse export."""

from __future__ import annotations

import asyncio
import json
from collections.abc import Iterator
from pathlib import Path
from typing import Any

import httpx
import pytest
from fastapi.testclient import TestClient

from portfolio_ai.config import Settings
from portfolio_ai.main import create_app
from portfolio_ai.observability import TraceStore, bind, record_event, unbind
from portfolio_ai.observability.langfuse import LangfuseExporter
from portfolio_ai.observability.redaction import sanitize_attributes
from portfolio_ai.observability.sse_events import observe_stream_event

TOKEN = "ops-token"
CONTENT_FILE = Path(__file__).resolve().parents[1] / "content" / "portfolio.json"


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,
        service_token=TOKEN,
        content_file=CONTENT_FILE,
        supabase_db_url=None,
        cache_backend="memory",
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def _auth() -> dict[str, str]:
    return {"X-Service-Token": TOKEN}


def test_redaction_drops_secrets_and_untrusted_content() -> None:
    cleaned = sanitize_attributes(
        {
            "model": "llama3.2",
            "promptTokens": 120,
            "completionTokens": 40,
            "authorization": "Bearer secret",
            "api_key": "key",
            "sessionId": "session",
            "question": "What is the salary?",
            "content": "retrieved text",
            "answer": "answer text",
            "summary": "private memory",
            "note": "x" * 400,
            "flag": True,
            "ratio": float("nan"),
            "nested": {"a": 1},
        }
    )

    assert cleaned["model"] == "llama3.2"
    assert cleaned["prompt_tokens"] == 120
    assert cleaned["completion_tokens"] == 40
    assert cleaned["flag"] is True
    assert len(str(cleaned["note"])) <= 160
    for key in (
        "authorization",
        "api_key",
        "session_id",
        "question",
        "content",
        "answer",
        "summary",
        "ratio",
        "nested",
    ):
        assert key not in cleaned


def test_trace_store_is_bounded_and_summarizes() -> None:
    store = TraceStore(capacity=2, max_events_per_trace=3)
    first = store.begin(method="GET", path="/v1/first")
    store.append(first, kind="cache", name="retrieval", status="hit", attributes={"hits": 2})
    store.finish(first, status_code=200)
    first_summary = store.summary()
    assert first_summary["eventsByKind"] == {"cache": 1}
    assert first_summary["latencyMs"]["p50"] is not None

    store.begin(method="POST", path="/v1/second")
    store.begin(method="POST", path="/v1/third")

    summary = store.summary()
    assert summary["storedTraces"] == 2
    assert summary["capacity"] == 2
    assert summary["eventsByKind"] == {}
    assert summary["latencyMs"]["p50"] is None
    assert store.get(first) is None
    assert len(store.list_traces(limit=10)) == 2


async def test_trace_store_publishes_to_subscribers() -> None:
    store = TraceStore()
    subscription = store.subscribe()
    try:
        trace_id = store.begin(method="POST", path="/v1/chat")
        store.append(
            trace_id,
            kind="llm",
            name="complete",
            attributes={
                "model": "fast",
                "prompt_tokens": 10,
                "completion_tokens": 5,
                "cache_tier": "exact",
            },
        )
        payload = await subscription.next(timeout=1)
        assert payload["type"] == "trace-event"
        assert payload["kind"] == "llm"
        assert payload["attributes"]["prompt_tokens"] == 10
        assert payload["attributes"]["completion_tokens"] == 5
    finally:
        subscription.close()


def test_stream_events_never_store_text_deltas_or_prompts() -> None:
    store = TraceStore()
    token = bind(store, store.begin(method="POST", path="/v1/chat"))
    try:
        observe_stream_event({"type": "delta", "text": "secret answer"})
        observe_stream_event(
            {
                "type": "meta",
                "retrieved": ["crm-sql-copilot"],
                "retrievalMode": "hybrid",
                "rerankMode": "llm",
                "cacheTier": "exact",
                "promptTokens": 100,
                "completionTokens": 50,
                "contentSource": "hybrid-rag",
            }
        )
        observe_stream_event(
            {
                "type": "tool",
                "name": "search_projects",
                "ok": False,
                "latencyMs": 12,
                "error": "timeout",
            }
        )
    finally:
        unbind(token)

    trace = store.list_traces(limit=1)[0]
    full = store.get(trace["id"])
    assert full is not None
    serialized = json.dumps(full)
    assert "secret answer" not in serialized
    kinds = [event["kind"] for event in full["events"]]
    assert kinds == ["retrieval", "cache", "request", "tool"]


def test_traced_request_returns_a_trace_id_and_history(client: TestClient) -> None:
    response = client.get("/v1/usage", headers=_auth())
    assert response.status_code == 200
    trace_id = response.headers["X-Trace-Id"]
    assert len(trace_id) == 32

    detail = client.get(f"/v1/ops/traces/{trace_id}", headers=_auth())
    assert detail.status_code == 200
    payload = detail.json()
    assert payload["path"] == "/v1/usage"
    assert payload["statusCode"] == 200


def test_health_and_ops_routes_are_not_traced(client: TestClient) -> None:
    assert "X-Trace-Id" not in client.get("/v1/health").headers
    assert "X-Trace-Id" not in client.get("/v1/ops/traces", headers=_auth()).headers


def test_ops_routes_require_the_service_token(client: TestClient) -> None:
    for path in ("/v1/ops/summary", "/v1/ops/traces", "/v1/ops/stream"):
        assert client.get(path).status_code == 401


def test_live_feed_starts_with_a_summary(client: TestClient) -> None:
    with client.stream("GET", "/v1/ops/stream", headers=_auth()) as response:
        assert response.status_code == 200
        assert response.headers["content-type"].startswith("text/event-stream")
        line = next(response.iter_lines())
        assert line.startswith("data: ")
        event = json.loads(line.removeprefix("data: "))
        assert event["type"] == "summary"
        assert "latencyMs" in event


async def test_langfuse_exporter_batches_sanitized_spans() -> None:
    exported = asyncio.Event()
    requests: list[dict[str, Any]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers["authorization"].startswith("Basic ")
        payload = json.loads(request.content)
        requests.append(payload)
        exported.set()
        return httpx.Response(207, json={"successes": []})

    store = TraceStore()
    subscription = store.subscribe()
    exporter = LangfuseExporter(
        host="https://langfuse.example",
        public_key="pk",
        secret_key="sk",
        transport=httpx.MockTransport(handler),
        batch_size=1,
        flush_seconds=0.2,
    )
    stop = asyncio.Event()
    task = asyncio.create_task(exporter.run(subscription, stop=stop))
    try:
        trace_id = store.begin(method="POST", path="/v1/chat")
        store.append(
            trace_id,
            kind="llm",
            name="complete",
            attributes={
                "model": "fast",
                "prompt_tokens": 9,
                "completion_tokens": 3,
                "question": "should never leave",
            },
        )
        await asyncio.wait_for(exported.wait(), timeout=2)
    finally:
        stop.set()
        await asyncio.wait_for(task, timeout=2)

    item = requests[0]["batch"][0]
    assert item["type"] == "span-create"
    assert item["body"]["traceId"] == trace_id
    assert item["body"]["metadata"]["prompt_tokens"] == 9
    assert "question" not in item["body"]["metadata"]
    assert exporter.snapshot()["exported"] == 1


def test_record_event_without_a_trace_is_a_noop() -> None:
    assert record_event("cache", "retrieval", "miss") is None
