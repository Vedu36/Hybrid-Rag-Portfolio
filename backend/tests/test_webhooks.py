"""GitHub webhook authentication, filtering, and size limits."""

from __future__ import annotations

import hashlib
import hmac
import json
from collections.abc import Iterator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from portfolio_ai.config import Settings
from portfolio_ai.main import create_app

CONTENT_FILE = Path(__file__).resolve().parents[1] / "content" / "portfolio.json"
SECRET = "webhook-secret"


def _app(*, secret: str | None = SECRET, max_bytes: int = 1_000_000) -> TestClient:
    settings = Settings(
        _env_file=None,
        content_file=CONTENT_FILE,
        supabase_db_url=None,
        rag_enabled=True,
        github_webhook_secret=secret,
        github_webhook_max_bytes=max_bytes,
        rag_github_username="Vedu36",
    )
    return TestClient(create_app(settings))


def _sign(body: bytes, secret: str = SECRET) -> str:
    return "sha256=" + hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


@pytest.fixture
def client() -> Iterator[TestClient]:
    with _app() as test_client:
        yield test_client


def test_ping_is_accepted_with_a_valid_signature(client: TestClient) -> None:
    body = b'{"zen": "hi"}'
    response = client.post(
        "/v1/webhooks/github",
        content=body,
        headers={
            "X-GitHub-Event": "ping",
            "X-Hub-Signature-256": _sign(body),
            "Content-Type": "application/json",
        },
    )
    assert response.status_code == 200
    assert response.json()["accepted"] is True


def test_invalid_signature_is_rejected(client: TestClient) -> None:
    body = b"{}"
    response = client.post(
        "/v1/webhooks/github",
        content=body,
        headers={
            "X-GitHub-Event": "ping",
            "X-Hub-Signature-256": "sha256=" + "0" * 64,
        },
    )
    assert response.status_code == 401


def test_missing_secret_fails_closed() -> None:
    with _app(secret=None) as client:
        body = b"{}"
        response = client.post(
            "/v1/webhooks/github",
            content=body,
            headers={"X-GitHub-Event": "ping", "X-Hub-Signature-256": _sign(body)},
        )
        assert response.status_code == 503


def test_owner_mismatch_is_ignored(client: TestClient) -> None:
    body = json.dumps(
        {
            "repository": {
                "name": "someone-else-repo",
                "owner": {"login": "not-vedu36"},
            }
        }
    ).encode()
    response = client.post(
        "/v1/webhooks/github",
        content=body,
        headers={"X-GitHub-Event": "push", "X-Hub-Signature-256": _sign(body)},
    )
    assert response.status_code == 200
    assert response.json()["accepted"] is False
    assert response.json()["reason"] == "repository_owner_mismatch"


def test_oversized_payload_is_rejected_before_processing() -> None:
    with _app(max_bytes=1_000) as client:
        body = b"{" + b"a" * 2_000 + b"}"
        response = client.post(
            "/v1/webhooks/github",
            content=body,
            headers={"X-GitHub-Event": "ping", "X-Hub-Signature-256": _sign(body)},
        )
        assert response.status_code == 413


def test_push_fails_closed_when_rag_is_not_configured(client: TestClient) -> None:
    body = json.dumps(
        {"repository": {"name": "Rag_Assignment", "owner": {"login": "Vedu36"}}}
    ).encode()
    response = client.post(
        "/v1/webhooks/github",
        content=body,
        headers={"X-GitHub-Event": "push", "X-Hub-Signature-256": _sign(body)},
    )
    assert response.status_code == 503
