"""Content snapshot loading, validation, and source sanitization."""

from __future__ import annotations

import json
from pathlib import Path

import httpx
import pytest

from portfolio_ai.content import ContentStore, ContentStoreError

SNAPSHOT = Path(__file__).resolve().parents[1] / "content" / "portfolio.json"


def test_file_source_uses_a_display_label_not_the_absolute_path() -> None:
    store = ContentStore.from_file(SNAPSHOT)
    assert store.summary().source == "portfolio.json"
    assert str(SNAPSHOT.parent) not in store.summary().source


async def test_url_source_strips_credentials_and_query() -> None:
    payload = json.loads(SNAPSHOT.read_text(encoding="utf-8"))
    transport = httpx.MockTransport(lambda request: httpx.Response(200, json=payload))

    store = await ContentStore.from_url(
        "https://user:secret@example.com/private/portfolio.json?token=abc",
        transport=transport,
        timeout_seconds=2,
    )

    assert store.summary().source == "https://example.com/private/portfolio.json"


async def test_url_source_rejects_non_http_schemes() -> None:
    with pytest.raises(ContentStoreError, match="absolute http"):
        await ContentStore.from_url("file:///etc/passwd")
