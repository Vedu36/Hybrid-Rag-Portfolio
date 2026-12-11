"""API contracts and authorization behavior."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from portfolio_ai.config import Settings
from portfolio_ai.main import create_app

TOKEN = "test-service-token"
CONTENT_FILE = Path(__file__).resolve().parents[1] / "content" / "portfolio.json"


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,
        service_token=TOKEN,
        ai_provider="ollama",
        ai_base_url="http://127.0.0.1:1",
        ai_model="llama3.2",
        content_file=CONTENT_FILE,
    )
    app = create_app(settings)
    with TestClient(app) as test_client:
        yield test_client


def _auth() -> dict[str, str]:
    return {"X-Service-Token": TOKEN}


def test_health_is_public(client: TestClient) -> None:
    response = client.get("/v1/health")
    assert response.status_code == 200
    body = response.json()
    assert body["ok"] is True
    assert body["content"]["projects"] == 6
    assert body["provider"]["provider"] == "ollama"
    assert body["provider"]["isLocal"] is True


def test_status_is_public_and_safe(client: TestClient) -> None:
    response = client.get("/v1/status")
    assert response.status_code == 200
    body = response.json()
    assert body["provider"] == "ollama"
    assert body["contentLoaded"] is True


def test_protected_routes_require_the_service_token(client: TestClient) -> None:
    assert client.get("/v1/content").status_code == 401
    assert client.get("/v1/evals/retrieval").status_code == 401
    assert client.post("/v1/diagnostics", json={"action": "ai"}).status_code == 401
    assert client.get("/v1/content", headers={"X-Service-Token": "wrong"}).status_code == 401


def test_content_catalog(client: TestClient) -> None:
    response = client.get("/v1/content", headers=_auth())
    assert response.status_code == 200
    body = response.json()
    assert body["summary"]["projects"] == 6
    assert len(body["catalog"]) == 6
    assert {entry["slug"] for entry in body["catalog"]} >= {"crm-sql-copilot", "research-agent"}


def test_content_ingest_reloads_the_file(client: TestClient) -> None:
    response = client.post("/v1/content/ingest", headers=_auth(), json={"source": "file"})
    assert response.status_code == 200
    assert response.json()["summary"]["projects"] == 6


def test_ingest_rejects_an_unconfigured_url_source(client: TestClient) -> None:
    response = client.post("/v1/content/ingest", headers=_auth(), json={"source": "url"})
    assert response.status_code == 400


def test_retrieval_evaluation_is_deterministic(client: TestClient) -> None:
    response = client.get("/v1/evals/retrieval", headers=_auth())
    assert response.status_code == 200
    body = response.json()
    assert body["limit"] == 3
    assert body["hitAtK"] >= 0.8
    assert len(body["cases"]) == 6


def test_diagnostics_reports_provider_failure_honestly(client: TestClient) -> None:
    response = client.post("/v1/diagnostics", headers=_auth(), json={"action": "ai"})
    assert response.status_code == 200
    body = response.json()
    assert body["ai"]["ok"] is False
    assert "Could not reach Ollama" in body["ai"]["error"]


def test_chat_streams_a_provider_error(client: TestClient) -> None:
    response = client.post(
        "/v1/chat",
        headers=_auth(),
        json={
            "conversationId": "test-conversation",
            "messages": [{"role": "user", "content": "Which project shows retrieval?"}],
        },
    )
    assert response.status_code == 200
    assert response.headers["content-type"].startswith("text/event-stream")
    assert '"type":"meta"' in response.text
    assert '"type":"error"' in response.text
    assert "Could not reach Ollama" in response.text


def test_chat_requires_a_user_message(client: TestClient) -> None:
    response = client.post(
        "/v1/chat",
        headers=_auth(),
        json={"messages": [{"role": "assistant", "content": "hello"}]},
    )
    assert response.status_code == 200
    assert '"type":"error"' in response.text
    assert "needs a user message" in response.text


def test_chat_rejects_invalid_conversation_ids(client: TestClient) -> None:
    response = client.post(
        "/v1/chat",
        headers=_auth(),
        json={
            "conversationId": "bad id with spaces",
            "messages": [{"role": "user", "content": "hi"}],
        },
    )
    assert response.status_code == 422
