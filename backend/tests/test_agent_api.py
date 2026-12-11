"""Agent API contracts: cookies, SSE, ownership, resume authorization, memory."""

from __future__ import annotations

from collections.abc import AsyncIterator
from types import SimpleNamespace
from typing import Any

import pytest
from fastapi.testclient import TestClient

from conftest import FakeEmbeddings, FakeMemoryStore
from portfolio_ai.agent.memory import MemoryManager, MemoryStorageError
from portfolio_ai.config import Settings
from portfolio_ai.main import create_app

COOKIE = "pa_agent_session"


class FakeGraph:
    async def astream(
        self,
        input_state: object,
        config: dict[str, Any] | None = None,
        stream_mode: str = "custom",
    ) -> AsyncIterator[dict[str, object]]:
        yield {"type": "route", "route": "answer"}
        yield {"type": "delta", "text": "hello"}
        return

    async def aget_state(self, config: dict[str, Any]) -> Any:
        return SimpleNamespace(next=(), tasks=(), values={})


class ResumeGraph:
    def __init__(self, owner_session_id: str, approval_id: str = "expected-id") -> None:
        self.owner_session_id = owner_session_id
        self.approval_id = approval_id

    async def aget_state(self, config: dict[str, Any]) -> Any:
        return SimpleNamespace(
            next=("sensitive",),
            values={"session_id": self.owner_session_id, "pending_approval": None},
            tasks=[
                SimpleNamespace(
                    interrupts=[SimpleNamespace(value={"approvalId": self.approval_id})]
                )
            ],
        )


class InterruptedGraph:
    def __init__(self, approval_id: str = "pending-approval-id") -> None:
        self.approval_id = approval_id
        self.stream_called = False

    async def aget_state(self, config: dict[str, Any]) -> Any:
        return SimpleNamespace(
            next=("sensitive",),
            values={"pending_approval": None},
            tasks=[
                SimpleNamespace(
                    interrupts=[SimpleNamespace(value={"approvalId": self.approval_id})]
                )
            ],
        )

    async def astream(self, *args: Any, **kwargs: Any) -> AsyncIterator[dict[str, object]]:
        self.stream_called = True
        if False:  # pragma: no cover - keeps this an async generator
            yield {}


@pytest.fixture
def client(agent_settings: Settings) -> Any:
    app = create_app(agent_settings)
    with TestClient(app) as test_client:
        app.state.agent_memory = MemoryManager(
            FakeMemoryStore(), FakeEmbeddings(), top_k=6, min_score=0.0
        )
        yield test_client


def _new_session(client: TestClient) -> str:
    response = client.post("/v1/agent/session")
    assert response.status_code == 200
    return response.json()["sessionId"]


def _cookie_value(client: TestClient) -> str:
    value = client.cookies.get(COOKIE)
    assert value
    return value


def test_session_cookie_is_signed_and_http_only(client: TestClient) -> None:
    response = client.post("/v1/agent/session")
    assert response.status_code == 200
    cookie = response.headers["set-cookie"]
    assert "HttpOnly" in cookie
    assert "SameSite=lax" in cookie
    first = response.json()["sessionId"]

    client.cookies.clear()
    second = _new_session(client)
    assert first != second


def test_chat_requires_a_valid_session(client: TestClient) -> None:
    client.cookies.clear()
    response = client.post(
        "/v1/agent/chat",
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 401


def test_chat_rejects_smuggled_identity_fields(client: TestClient) -> None:
    _new_session(client)
    response = client.post(
        "/v1/agent/chat",
        json={
            "messages": [{"role": "user", "content": "hi"}],
            "sessionId": "forged",
        },
    )
    assert response.status_code == 422


def test_chat_streams_custom_events(client: TestClient) -> None:
    _new_session(client)
    client.app.state.agent_graph = FakeGraph()
    response = client.post(
        "/v1/agent/chat",
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 200
    assert 'data: {"type":"meta"' in response.text
    assert '"type":"delta"' in response.text
    assert response.text.rstrip().endswith('data: {"type":"done"}')


def test_memory_is_isolated_between_sessions(client: TestClient) -> None:
    session_a = _new_session(client)
    token_a = _cookie_value(client)

    created = client.post(
        "/v1/agent/memory",
        json={"content": "name: Ada", "kind": "name", "dedupKey": "profile:name"},
    )
    assert created.status_code == 201
    item_id = created.json()["id"]
    assert client.get("/v1/agent/memory").json()["count"] == 1

    client.cookies.clear()
    session_b = _new_session(client)
    assert session_b != session_a
    assert client.get("/v1/agent/memory").json()["count"] == 0
    assert client.delete(f"/v1/agent/memory/{item_id}").json()["deleted"] is False
    assert (
        client.patch(f"/v1/agent/memory/{item_id}", json={"content": "hijacked"}).status_code == 404
    )

    client.cookies.clear()
    client.cookies.set(COOKIE, token_a)
    assert client.get("/v1/agent/memory").json()["count"] == 1


def test_memory_write_update_and_delete(client: TestClient) -> None:
    _new_session(client)
    created = client.post(
        "/v1/agent/memory",
        json={"content": "name: Ada", "kind": "name"},
    )
    item_id = created.json()["id"]
    updated = client.patch(f"/v1/agent/memory/{item_id}", json={"confidence": 0.95})
    assert updated.status_code == 200
    assert updated.json()["confidence"] == 0.95
    assert client.delete(f"/v1/agent/memory/{item_id}").json()["deleted"] is True
    assert client.delete(f"/v1/agent/memory/{item_id}").json()["deleted"] is False
    assert client.get("/v1/agent/memory").json()["count"] == 0


def test_memory_path_ids_must_be_uuids(client: TestClient) -> None:
    _new_session(client)
    assert client.delete("/v1/agent/memory/not-a-uuid").status_code == 422
    assert client.patch("/v1/agent/memory/not-a-uuid", json={"content": "x"}).status_code == 422


def test_memory_storage_failure_returns_503(
    client: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    _new_session(client)
    manager = client.app.state.agent_memory

    async def boom(*args: Any, **kwargs: Any) -> None:
        raise MemoryStorageError("database unavailable")

    monkeypatch.setattr(manager._store, "ensure_session", boom)
    response = client.post("/v1/agent/memory", json={"content": "name: Ada"})
    assert response.status_code == 503


def test_chat_reports_a_pending_approval_without_starting_a_turn(client: TestClient) -> None:
    _new_session(client)
    graph = InterruptedGraph()
    client.app.state.agent_graph = graph

    response = client.post(
        "/v1/agent/chat",
        json={"messages": [{"role": "user", "content": "hi"}]},
    )
    assert response.status_code == 200
    assert '"type":"interrupted"' in response.text
    assert graph.stream_called is False


def test_resume_rejects_another_sessions_checkpoint(client: TestClient) -> None:
    session_a = _new_session(client)
    client.cookies.clear()
    _new_session(client)
    client.app.state.agent_graph = ResumeGraph(session_a)

    response = client.post(
        "/v1/agent/resume",
        json={
            "approvalId": "expected-id",
            "approved": True,
            "conversationId": "default",
        },
    )
    assert response.status_code == 403


def test_resume_rejects_a_mismatched_approval_id(client: TestClient) -> None:
    session_a = _new_session(client)
    client.app.state.agent_graph = ResumeGraph(session_a)

    response = client.post(
        "/v1/agent/resume",
        json={
            "approvalId": "wrong-id-123",
            "approved": True,
            "conversationId": "default",
        },
    )
    assert response.status_code == 403


def test_resume_requires_a_session(client: TestClient) -> None:
    client.cookies.clear()
    response = client.post(
        "/v1/agent/resume",
        json={"approvalId": "expected-id", "approved": True},
    )
    assert response.status_code == 401


def test_admin_memory_listing_requires_the_service_token(client: TestClient) -> None:
    session_a = _new_session(client)
    client.post("/v1/agent/memory", json={"content": "name: Ada", "kind": "name"})
    path = f"/v1/agent/admin/sessions/{session_a}/memory"

    assert client.get(path).status_code == 401
    response = client.get(path, headers={"X-Service-Token": "test-service-token"})
    assert response.status_code == 200
    assert response.json()["count"] == 1


def test_agent_disabled_returns_503() -> None:
    settings = Settings(
        agent_enabled=False,
        agent_session_secret=None,
        rag_enabled=False,
        supabase_db_url=None,
        cache_backend="memory",
    )
    with TestClient(create_app(settings)) as client:
        assert client.post("/v1/agent/session").status_code == 503
        assert (
            client.post(
                "/v1/agent/chat", json={"messages": [{"role": "user", "content": "hi"}]}
            ).status_code
            == 503
        )


def test_short_session_secret_keeps_agents_disabled() -> None:
    settings = Settings(
        agent_enabled=True,
        agent_session_secret="short",
        rag_enabled=False,
        supabase_db_url=None,
        cache_backend="memory",
    )
    assert settings.agent_configured is False
    with TestClient(create_app(settings)) as client:
        assert client.post("/v1/agent/session").status_code == 503


def test_memory_endpoints_return_503_without_a_database(client: TestClient) -> None:
    _new_session(client)
    client.app.state.agent_memory = None
    assert client.get("/v1/agent/memory").status_code == 503
    assert client.post("/v1/agent/memory", json={"content": "name: Ada"}).status_code == 503
