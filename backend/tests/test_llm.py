"""Provider gateway behavior with mocked HTTP transports."""

from __future__ import annotations

from collections.abc import AsyncIterator

import httpx
import pytest

from portfolio_ai.config import Settings
from portfolio_ai.llm import LlmGateway, ProviderError


async def _collect(gateway: LlmGateway) -> list[str]:
    return [token async for token in gateway.stream([{"role": "user", "content": "hi"}])]


def _ollama_settings(**overrides: object) -> Settings:
    return Settings(
        _env_file=None,
        ai_provider="ollama",
        ai_base_url="http://provider.test",
        ai_model="llama3.2",
        **overrides,
    )


def _openai_settings(**overrides: object) -> Settings:
    return Settings(
        _env_file=None,
        ai_provider="openai",
        ai_base_url="https://provider.test/v1",
        ai_model="test-model",
        ai_api_key="secret",
        **overrides,
    )


async def test_ollama_ndjson_stream() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/chat"
        return httpx.Response(
            200,
            content=(b'{"message":{"content":"Hello "}}\n{"message":{"content":"world"}}\n'),
        )

    gateway = LlmGateway(_ollama_settings(), transport=httpx.MockTransport(handler))
    assert await _collect(gateway) == ["Hello ", "world"]


async def test_openai_sse_stream() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/v1/chat/completions"
        assert request.headers["authorization"] == "Bearer secret"
        return httpx.Response(
            200,
            content=(b'data: {"choices":[{"delta":{"content":"Hi"}}]}\n\ndata: [DONE]\n\n'),
        )

    gateway = LlmGateway(_openai_settings(), transport=httpx.MockTransport(handler))
    assert await _collect(gateway) == ["Hi"]


async def test_missing_ollama_model_is_actionable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(404, json={"error": "model not found"})

    gateway = LlmGateway(_ollama_settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError, match=r"ollama pull llama3\.2"):
        await _collect(gateway)


async def test_connection_errors_are_sanitized_and_actionable() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    gateway = LlmGateway(_ollama_settings(), transport=httpx.MockTransport(handler))
    with pytest.raises(ProviderError, match="Could not reach Ollama"):
        await _collect(gateway)


class _BrokenStream(httpx.AsyncByteStream):
    async def __aiter__(self) -> AsyncIterator[bytes]:
        yield b'{"message":{"content":"Hel"}}\n'
        raise httpx.ReadError("connection reset")


async def test_mid_stream_failures_are_reported_as_provider_errors() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, stream=_BrokenStream())

    gateway = LlmGateway(_ollama_settings(), transport=httpx.MockTransport(handler))
    received: list[str] = []
    with pytest.raises(ProviderError, match="mid-stream"):
        async for token in gateway.stream([{"role": "user", "content": "hi"}]):
            received.append(token)
    assert received == ["Hel"]


async def test_probe_reports_model_availability() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.url.path == "/api/tags"
        return httpx.Response(200, json={"models": [{"name": "llama3.2:latest"}]})

    gateway = LlmGateway(_ollama_settings(), transport=httpx.MockTransport(handler))
    result = await gateway.probe()
    assert result.ok is True
    assert result.model_available is True
    assert result.host == "http://provider.test"


async def test_probe_failure_is_reported_without_secrets() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        raise httpx.ConnectError("connection refused", request=request)

    gateway = LlmGateway(_openai_settings(), transport=httpx.MockTransport(handler))
    result = await gateway.probe()
    assert result.ok is False
    assert result.error is not None
    assert "secret" not in result.error
