"""Gateway behavior with mocked Groq transports: routing, retries, cache, budget."""

from __future__ import annotations

import json

import httpx
import pytest

from portfolio_ai.config import Settings
from portfolio_ai.gateway.cache import CacheRegistry, MemoryCache
from portfolio_ai.gateway.resilience import CircuitBreakerRegistry
from portfolio_ai.gateway.routing import ModelRouter
from portfolio_ai.gateway.usage import UsageLedger
from portfolio_ai.llm import LlmGateway, ProviderError

MESSAGES = [{"role": "user", "content": "What is the SQL_RAG_ChatBot repo?"}]


def _settings(**overrides: object) -> Settings:
    values: dict[str, object] = {
        "_env_file": None,
        "ai_provider": "groq",
        "ai_base_url": "https://groq.test/v1",
        "groq_api_key": "secret-key",
        "gateway_fast_model": "fast-model",
        "gateway_strong_model": "strong-model",
        "gateway_helper_model": "helper-model",
        "gateway_complexity_threshold": 3,
        "gateway_max_retries": 2,
        "gateway_backoff_base_seconds": 0.001,
        "gateway_backoff_max_seconds": 0.001,
        "gateway_daily_token_budget": 0,
    }
    values.update(overrides)
    return Settings(**values)


def _completion(model: str, text: str = "Grounded answer.") -> httpx.Response:
    return httpx.Response(
        200,
        json={
            "model": model,
            "choices": [{"message": {"role": "assistant", "content": text}}],
            "usage": {"prompt_tokens": 11, "completion_tokens": 7},
        },
    )


def _gateway(handler: object, **overrides: object) -> LlmGateway:
    settings = _settings(**overrides)
    return LlmGateway(
        settings,
        transport=httpx.MockTransport(handler),  # type: ignore[arg-type]
        cache=CacheRegistry(prefix="t", backend=MemoryCache()),
        usage=UsageLedger(daily_token_budget=settings.gateway_daily_token_budget),
        router=ModelRouter(settings),
        breakers=CircuitBreakerRegistry(),
    )


async def test_simple_question_uses_the_fast_model() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body["model"])
        return _completion(body["model"])

    gateway = _gateway(handler)
    result = await gateway.complete_with_meta(MESSAGES)
    assert seen == ["fast-model"]
    assert result.complexity == "fast"
    assert result.prompt_tokens == 11
    assert result.completion_tokens == 7


async def test_complex_question_uses_the_strong_model() -> None:
    seen: list[str] = []
    question = (
        "Compare the RAG architecture and the agent design, explain the trade-offs "
        "in detail, and analyze failure modes step by step?"
    )

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body["model"])
        return _completion(body["model"])

    gateway = _gateway(handler)
    result = await gateway.complete_with_meta([{"role": "user", "content": question}])
    assert seen == ["strong-model"]
    assert result.complexity == "strong"


async def test_exact_completion_cache_avoids_the_second_call() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        return _completion("fast-model")

    gateway = _gateway(handler)
    first = await gateway.complete_with_meta(MESSAGES)
    second = await gateway.complete_with_meta(MESSAGES)
    assert calls == 1
    assert first.cache_tier is None
    assert second.cache_tier == "exact"
    assert second.text == first.text


async def test_retries_a_transient_503_before_succeeding() -> None:
    calls = 0

    def handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls < 3:
            return httpx.Response(503, text="busy")
        return _completion("fast-model")

    gateway = _gateway(handler)
    result = await gateway.complete_with_meta(MESSAGES)
    assert calls == 3
    assert result.text == "Grounded answer."
    assert result.attempts == 3


async def test_falls_back_to_the_stronger_model() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        seen.append(body["model"])
        if body["model"] == "fast-model":
            return httpx.Response(500, text="down")
        return _completion(body["model"], "Fallback answer.")

    gateway = _gateway(handler)
    result = await gateway.complete_with_meta(MESSAGES)
    assert result.model == "strong-model"
    assert result.fallback_used is True
    assert result.text == "Fallback answer."
    assert seen.count("fast-model") == 3  # one call plus two retries


async def test_circuit_breaker_opens_after_repeated_failures() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="down")

    gateway = _gateway(handler, gateway_circuit_failure_threshold=1)
    with pytest.raises(ProviderError):
        await gateway.complete_with_meta(MESSAGES)
    with pytest.raises(ProviderError, match="temporarily unavailable"):
        await gateway.complete_with_meta(MESSAGES)


async def test_budget_exhaustion_blocks_generation() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _completion("fast-model")

    gateway = _gateway(handler, gateway_daily_token_budget=10)
    with pytest.raises(ProviderError, match="budget"):
        await gateway.complete_with_meta(MESSAGES)


async def test_json_mode_retries_without_response_format_on_400() -> None:
    payloads: list[dict[str, object]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content)
        payloads.append(body)
        if "response_format" in body:
            return httpx.Response(400, text="unsupported response_format")
        return _completion("fast-model", '{"ok": true}')

    gateway = _gateway(handler, gateway_max_retries=0)
    text = await gateway.complete(MESSAGES, use_cache=False, json_mode=True)
    assert text == '{"ok": true}'
    assert len(payloads) == 2
    assert "response_format" not in payloads[1]


async def test_cache_keys_never_include_the_api_key() -> None:
    registry = CacheRegistry(prefix="t", backend=MemoryCache())
    gateway = LlmGateway(
        _settings(),
        transport=httpx.MockTransport(lambda request: _completion("fast-model")),
        cache=registry,
        usage=UsageLedger(daily_token_budget=0),
        router=ModelRouter(_settings()),
        breakers=CircuitBreakerRegistry(),
    )
    await gateway.complete(MESSAGES)
    await gateway.complete(MESSAGES)
    snapshot = registry.snapshot()
    assert snapshot["sets"] == 1
    assert "secret-key" not in json.dumps(snapshot)
