"""RAG API behavior when the database is not configured."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from portfolio_ai.config import Settings
from portfolio_ai.main import create_app
from portfolio_ai.schemas import RagSearchRequest

TOKEN = "test-service-token"
CONTENT_FILE = Path(__file__).resolve().parents[1] / "content" / "portfolio.json"


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,
        service_token=TOKEN,
        content_file=CONTENT_FILE,
        supabase_db_url=None,
        rag_enabled=True,
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def _auth() -> dict[str, str]:
    return {"X-Service-Token": TOKEN}


def test_rag_routes_require_the_service_token(client: TestClient) -> None:
    assert client.get("/v1/rag/status").status_code == 401
    assert client.post("/v1/rag/search", json={"query": "rag"}).status_code == 401


def test_status_reports_unconfigured(client: TestClient) -> None:
    response = client.get("/v1/rag/status", headers=_auth())
    assert response.status_code == 200
    body = response.json()
    assert body["configured"] is False
    assert body["reachable"] is False
    assert body["embeddingDimensions"] == 384
    assert body["documents"] == 0


def test_search_and_ingest_fail_closed(client: TestClient) -> None:
    search = client.post("/v1/rag/search", headers=_auth(), json={"query": "rag"})
    assert search.status_code == 503
    assert "SUPABASE_DB_URL" in search.json()["detail"]
    ingest = client.post("/v1/rag/ingest", headers=_auth(), json={"sources": ["resume"]})
    assert ingest.status_code == 503


def test_filters_reject_unknown_fields() -> None:
    with pytest.raises(ValidationError):
        RagSearchRequest.model_validate({"query": "rag", "filters": {"unknown": "x"}})
    with pytest.raises(ValidationError):
        RagSearchRequest.model_validate({"query": "rag", "filters": {"metadata": {"Bad Key": "x"}}})
