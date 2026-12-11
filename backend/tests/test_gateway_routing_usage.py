"""Complexity routing and token accounting."""

from __future__ import annotations

import pytest

from portfolio_ai.config import Settings
from portfolio_ai.gateway.routing import ModelRouter, classify_complexity
from portfolio_ai.gateway.usage import (
    PriceRates,
    TokenBudgetExceededError,
    UsageLedger,
    estimate_tokens,
)


def _settings() -> Settings:
    return Settings(
        _env_file=None,
        ai_provider="groq",
        groq_api_key="test",
        gateway_fast_model="fast-model",
        gateway_strong_model="strong-model",
        gateway_helper_model="helper-model",
        gateway_complexity_threshold=3,
    )


def test_simple_lookup_routes_to_the_fast_model() -> None:
    assessment = classify_complexity("What is the SQL_RAG_ChatBot repo?")
    assert assessment.tier == "fast"
    route = ModelRouter(_settings()).route("answer", assessment)
    assert route.primary_model == "fast-model"


def test_complex_question_routes_to_the_strong_model() -> None:
    assessment = classify_complexity(
        "Compare the RAG pipeline and the gradient agent architecture, and explain "
        "the trade-offs step by step?"
    )
    assert assessment.tier == "strong"
    route = ModelRouter(_settings()).route("answer", assessment)
    assert route.primary_model == "strong-model"
    assert "fast-model" in route.fallback_models


def test_helper_tasks_always_use_the_helper_model() -> None:
    route = ModelRouter(_settings()).route("rewrite")
    assert route.primary_model == "helper-model"


def test_non_groq_providers_do_not_route() -> None:
    settings = Settings(_env_file=None, ai_provider="ollama", ai_model="local-model")
    route = ModelRouter(settings).route("answer")
    assert route.primary_model == "local-model"
    assert route.fallback_models == ()


def test_usage_budget_blocks_and_resets_by_day() -> None:
    ledger = UsageLedger(daily_token_budget=100)
    ledger.check_budget(50)
    ledger.record_call(model="m", task="answer", prompt_tokens=40, completion_tokens=20)
    assert ledger.budget_remaining() == 40
    with pytest.raises(TokenBudgetExceededError):
        ledger.check_budget(50)


def test_usage_reports_tokens_without_inventing_prices() -> None:
    ledger = UsageLedger(daily_token_budget=0)
    ledger.record_call(model="m", task="answer", prompt_tokens=100, completion_tokens=50)
    ledger.record_cache_hit(tier="completion", prompt_tokens=100, completion_tokens=50)
    snapshot = ledger.snapshot()
    assert snapshot["promptTokens"] == 100
    assert snapshot["avoidedTotalTokens"] == 150
    assert snapshot["estimatedCostUsd"] is None
    assert snapshot["estimatedSavingsUsd"] is None

    priced = ledger.snapshot(PriceRates(input_per_million=1.0, output_per_million=2.0))
    assert priced["estimatedCostUsd"] == pytest.approx(0.0002)
    assert priced["estimatedSavingsUsd"] == pytest.approx(0.0002)


def test_token_estimate_is_deterministic() -> None:
    assert estimate_tokens("") == 0
    assert estimate_tokens("abcd") == 1
    assert estimate_tokens("a" * 40) == 10
