"""Resilience policies: retries, backoff classification, and circuit breakers."""

from __future__ import annotations

import pytest

from portfolio_ai.gateway.resilience import (
    CircuitBreaker,
    CircuitState,
    RetryPolicy,
    retry_async,
)


async def test_retry_async_stops_after_success() -> None:
    attempts = 0

    async def operation() -> str:
        nonlocal attempts
        attempts += 1
        if attempts < 3:
            raise RuntimeError("transient")
        return "ok"

    policy = RetryPolicy(attempts=2, base_delay_seconds=0.0, max_delay_seconds=0.0)
    assert await retry_async(operation, policy) == "ok"
    assert attempts == 3


async def test_retry_async_respects_non_retryable_errors() -> None:
    attempts = 0

    async def operation() -> str:
        nonlocal attempts
        attempts += 1
        raise ValueError("permanent")

    policy = RetryPolicy(attempts=3, base_delay_seconds=0.0, max_delay_seconds=0.0)
    with pytest.raises(ValueError):
        await retry_async(operation, policy, should_retry=lambda _exc: False)
    assert attempts == 1


def test_backoff_is_bounded() -> None:
    policy = RetryPolicy(attempts=4, base_delay_seconds=0.1, max_delay_seconds=1.0)
    delays = [policy.delay(attempt) for attempt in range(6)]
    assert all(0.0 <= delay <= 1.0 for delay in delays)


def test_circuit_opens_after_threshold_and_cools_down(monkeypatch: pytest.MonkeyPatch) -> None:
    import portfolio_ai.gateway.resilience as resilience

    now = 1000.0
    monkeypatch.setattr(resilience.time, "monotonic", lambda: now)
    breaker = CircuitBreaker(name="provider", failure_threshold=2, cooldown_seconds=10.0)
    assert breaker.allow() is True
    breaker.record_failure()
    assert breaker.state is CircuitState.CLOSED
    breaker.record_failure()
    assert breaker.state is CircuitState.OPEN
    assert breaker.allow() is False

    now = 1011.0
    assert breaker.allow() is True
    assert breaker.state is CircuitState.HALF_OPEN
    breaker.record_success()
    assert breaker.state is CircuitState.CLOSED
