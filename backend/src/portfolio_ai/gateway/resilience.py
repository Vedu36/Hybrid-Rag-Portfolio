"""Retries, exponential backoff, timeouts, and circuit breakers.

The breaker is intentionally small and synchronous: it guards provider calls
from a single event loop and records a bounded failure window. Retries are
async and use full-jitter exponential backoff. Both are dependency-free.
"""

from __future__ import annotations

import asyncio
import random
import threading
import time
from collections.abc import Awaitable, Callable, Sequence
from dataclasses import dataclass
from enum import StrEnum
from typing import TypeVar

T = TypeVar("T")


class CircuitState(StrEnum):
    CLOSED = "closed"
    OPEN = "open"
    HALF_OPEN = "half_open"


class CircuitOpenError(RuntimeError):
    """The provider circuit is open; callers should use a fallback."""


class RetryExhaustedError(RuntimeError):
    """All retry attempts failed."""


@dataclass(frozen=True, slots=True)
class RetryPolicy:
    attempts: int = 2
    base_delay_seconds: float = 0.25
    max_delay_seconds: float = 4.0
    retry_statuses: frozenset[int] = frozenset({408, 409, 425, 429, 500, 502, 503, 504})

    def delay(self, attempt: int) -> float:
        """Full-jitter exponential backoff for a zero-based attempt index."""
        ceiling = min(self.max_delay_seconds, self.base_delay_seconds * (2**attempt))
        return random.uniform(0.0, ceiling)


class CircuitBreaker:
    def __init__(
        self,
        *,
        name: str,
        failure_threshold: int = 4,
        cooldown_seconds: float = 30.0,
    ) -> None:
        self.name = name
        self._failure_threshold = max(1, failure_threshold)
        self._cooldown = cooldown_seconds
        self._state = CircuitState.CLOSED
        self._failures = 0
        self._opened_at = 0.0
        self._lock = threading.Lock()

    @property
    def state(self) -> CircuitState:
        with self._lock:
            return self._resolve_state()

    def _resolve_state(self) -> CircuitState:
        if (
            self._state == CircuitState.OPEN
            and time.monotonic() - self._opened_at >= self._cooldown
        ):
            self._state = CircuitState.HALF_OPEN
        return self._state

    def allow(self) -> bool:
        with self._lock:
            return self._resolve_state() is not CircuitState.OPEN

    def record_success(self) -> None:
        with self._lock:
            self._state = CircuitState.CLOSED
            self._failures = 0
            self._opened_at = 0.0

    def record_failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._state is CircuitState.HALF_OPEN or self._failures >= self._failure_threshold:
                self._state = CircuitState.OPEN
                self._opened_at = time.monotonic()

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            state = self._resolve_state()
            remaining = 0.0
            if state is CircuitState.OPEN:
                remaining = max(0.0, self._cooldown - (time.monotonic() - self._opened_at))
            return {
                "name": self.name,
                "state": state.value,
                "failures": self._failures,
                "failureThreshold": self._failure_threshold,
                "cooldownSeconds": self._cooldown,
                "retryInSeconds": round(remaining, 2),
            }


async def retry_async(
    operation: Callable[[], Awaitable[T]],
    policy: RetryPolicy,
    *,
    should_retry: Callable[[Exception], bool] | None = None,
    on_retry: Callable[[int, Exception, float], None] | None = None,
) -> T:
    """Run ``operation`` with bounded retries and jittered exponential backoff."""
    last_error: Exception | None = None
    for attempt in range(policy.attempts + 1):
        try:
            return await operation()
        except Exception as exc:  # classified by should_retry
            last_error = exc
            retryable = should_retry(exc) if should_retry else True
            if not retryable or attempt >= policy.attempts:
                raise
            delay = policy.delay(attempt)
            if on_retry:
                on_retry(attempt, exc, delay)
            await asyncio.sleep(delay)
    raise RetryExhaustedError("All retry attempts failed.") from last_error


class CircuitBreakerRegistry:
    def __init__(self) -> None:
        self._breakers: dict[str, CircuitBreaker] = {}
        self._lock = threading.Lock()

    def get(
        self,
        name: str,
        *,
        failure_threshold: int = 4,
        cooldown_seconds: float = 30.0,
    ) -> CircuitBreaker:
        with self._lock:
            breaker = self._breakers.get(name)
            if breaker is None:
                breaker = CircuitBreaker(
                    name=name,
                    failure_threshold=failure_threshold,
                    cooldown_seconds=cooldown_seconds,
                )
                self._breakers[name] = breaker
            return breaker

    def snapshot(self) -> list[dict[str, object]]:
        with self._lock:
            return [breaker.snapshot() for breaker in self._breakers.values()]


def status_is_retryable(status: int, statuses: Sequence[int] | frozenset[int]) -> bool:
    return status in statuses


__all__ = [
    "CircuitBreaker",
    "CircuitBreakerRegistry",
    "CircuitOpenError",
    "CircuitState",
    "RetryExhaustedError",
    "RetryPolicy",
    "retry_async",
    "status_is_retryable",
]
