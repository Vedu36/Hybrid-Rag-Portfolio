"""Operational gateway routes expose snapshots without secrets."""

from __future__ import annotations

from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from portfolio_ai.config import Settings
from portfolio_ai.main import create_app

TOKEN = "ops-token"
CONTENT_FILE = Path(__file__).resolve().parents[1] / "content" / "portfolio.json"


@pytest.fixture(scope="module")
def client() -> Iterator[TestClient]:
    settings = Settings(
        _env_file=None,
        service_token=TOKEN,
        content_file=CONTENT_FILE,
        supabase_db_url=None,
        rag_enabled=True,
        cache_backend="memory",
    )
    with TestClient(create_app(settings)) as test_client:
        yield test_client


def _auth() -> dict[str, str]:
    return {"X-Service-Token": TOKEN}


def test_gateway_routes_require_the_service_token(client: TestClient) -> None:
    for path in ("/v1/gateway/status", "/v1/cache/health", "/v1/usage"):
        assert client.get(path).status_code == 401


def test_gateway_status_reports_router_and_cache(client: TestClient) -> None:
    response = client.get("/v1/gateway/status", headers=_auth())
    assert response.status_code == 200
    body = response.json()
    assert body["cacheBackend"] == "memory"
    assert body["router"]["fastModel"]
    assert body["router"]["strongModel"]
    assert body["circuits"] == []
    assert "usage" in body
    assert "secret" not in response.text.lower()


def test_cache_health_pings_the_backend(client: TestClient) -> None:
    response = client.get("/v1/cache/health", headers=_auth())
    assert response.status_code == 200
    body = response.json()
    assert body["healthy"] is True
    assert body["backend"] == "memory"


def test_usage_route_reports_tokens_without_prices(client: TestClient) -> None:
    response = client.get("/v1/usage", headers=_auth())
    assert response.status_code == 200
    body = response.json()
    assert body["estimatedCostUsd"] is None
    assert body["priceConfigured"] is False


def test_cache_invalidation_fails_closed_without_rag(client: TestClient) -> None:
    response = client.post(
        "/v1/cache/invalidate",
        headers=_auth(),
        json={"dependencies": ["resume"]},
    )
    assert response.status_code == 503


def test_cache_invalidation_rejects_unknown_dependencies(client: TestClient) -> None:
    response = client.post(
        "/v1/cache/invalidate",
        headers=_auth(),
        json={"dependencies": ["../etc/passwd"]},
    )
    assert response.status_code == 422
