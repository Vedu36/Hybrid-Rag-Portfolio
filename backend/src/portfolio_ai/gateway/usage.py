"""Token estimation, budgets, usage accounting, and optional cost estimates.

Token counts are deterministic estimates (characters / 4) unless the provider
reports exact usage. Monetary values are only produced when the operator sets
published per-million rates; otherwise only tokens and avoided calls are
reported. This avoids inventing prices.
"""

from __future__ import annotations

import math
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

TOKENS_PER_CHAR = 0.25


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, math.ceil(len(text) * TOKENS_PER_CHAR))


def estimate_messages_tokens(messages: list[dict[str, str]] | tuple[dict[str, str], ...]) -> int:
    """Estimate prompt tokens for chat messages including small role overhead."""
    total = 0
    for message in messages:
        total += estimate_tokens(message.get("content", "")) + 4
    return total


@dataclass(frozen=True, slots=True)
class PriceRates:
    input_per_million: float | None = None
    output_per_million: float | None = None

    @property
    def configured(self) -> bool:
        return self.input_per_million is not None and self.output_per_million is not None

    def cost(self, prompt_tokens: int, completion_tokens: int) -> float | None:
        if self.input_per_million is None or self.output_per_million is None:
            return None
        return round(
            (prompt_tokens * self.input_per_million + completion_tokens * self.output_per_million)
            / 1_000_000,
            6,
        )


class TokenBudgetExceededError(RuntimeError):
    """The configured token budget would be exceeded by this request."""


@dataclass(slots=True)
class _Totals:
    calls: int = 0
    prompt_tokens: int = 0
    completion_tokens: int = 0
    avoided_prompt_tokens: int = 0
    avoided_completion_tokens: int = 0
    retries: int = 0
    fallbacks: int = 0
    cache_hits: dict[str, int] = field(default_factory=dict)


class UsageLedger:
    """Thread-safe in-process usage ledger with a rolling daily token budget."""

    def __init__(self, *, daily_token_budget: int = 0) -> None:
        self._budget = daily_token_budget
        self._lock = threading.Lock()
        self._totals = _Totals()
        self._by_model: dict[str, int] = {}
        self._by_task: dict[str, int] = {}
        self._day = datetime.now(UTC).date().isoformat()
        self._day_tokens = 0
        self._started_at = datetime.now(UTC).isoformat(timespec="seconds")

    def _roll_day(self) -> None:
        today = datetime.now(UTC).date().isoformat()
        if today != self._day:
            self._day = today
            self._day_tokens = 0

    def budget_remaining(self) -> int | None:
        if self._budget <= 0:
            return None
        with self._lock:
            self._roll_day()
            return max(0, self._budget - self._day_tokens)

    def check_budget(self, estimated_tokens: int) -> None:
        remaining = self.budget_remaining()
        if remaining is not None and estimated_tokens > remaining:
            raise TokenBudgetExceededError(
                "The daily token budget is exhausted. Try again after the UTC day resets."
            )

    def record_call(
        self,
        *,
        model: str,
        task: str,
        prompt_tokens: int,
        completion_tokens: int,
        retries: int = 0,
        fallback_used: bool = False,
    ) -> None:
        with self._lock:
            self._roll_day()
            self._totals.calls += 1
            self._totals.prompt_tokens += prompt_tokens
            self._totals.completion_tokens += completion_tokens
            self._totals.retries += retries
            if fallback_used:
                self._totals.fallbacks += 1
            self._by_model[model] = self._by_model.get(model, 0) + prompt_tokens + completion_tokens
            self._by_task[task] = self._by_task.get(task, 0) + prompt_tokens + completion_tokens
            self._day_tokens += prompt_tokens + completion_tokens

    def record_cache_hit(
        self,
        *,
        tier: str,
        prompt_tokens: int,
        completion_tokens: int,
    ) -> None:
        with self._lock:
            self._roll_day()
            self._totals.cache_hits[tier] = self._totals.cache_hits.get(tier, 0) + 1
            self._totals.avoided_prompt_tokens += prompt_tokens
            self._totals.avoided_completion_tokens += completion_tokens

    def snapshot(self, rates: PriceRates | None = None) -> dict[str, Any]:
        with self._lock:
            self._roll_day()
            prompt = self._totals.prompt_tokens
            completion = self._totals.completion_tokens
            avoided_prompt = self._totals.avoided_prompt_tokens
            avoided_completion = self._totals.avoided_completion_tokens
            totals = {
                "calls": self._totals.calls,
                "promptTokens": prompt,
                "completionTokens": completion,
                "totalTokens": prompt + completion,
                "retries": self._totals.retries,
                "fallbacks": self._totals.fallbacks,
                "cacheHits": dict(sorted(self._totals.cache_hits.items())),
                "avoidedPromptTokens": avoided_prompt,
                "avoidedCompletionTokens": avoided_completion,
                "avoidedTotalTokens": avoided_prompt + avoided_completion,
                "byModel": dict(sorted(self._by_model.items())),
                "byTask": dict(sorted(self._by_task.items())),
                "day": self._day,
                "dayTokens": self._day_tokens,
                "dailyTokenBudget": self._budget,
                "budgetRemaining": self.budget_remaining_unlocked(),
                "startedAt": self._started_at,
                "estimatedCostUsd": None,
                "estimatedSavingsUsd": None,
                "priceConfigured": bool(rates and rates.configured),
            }
        if rates and rates.configured:
            totals["estimatedCostUsd"] = rates.cost(prompt, completion)
            totals["estimatedSavingsUsd"] = rates.cost(avoided_prompt, avoided_completion)
        return totals

    def budget_remaining_unlocked(self) -> int | None:
        if self._budget <= 0:
            return None
        return max(0, self._budget - self._day_tokens)


__all__ = [
    "PriceRates",
    "TokenBudgetExceededError",
    "UsageLedger",
    "estimate_messages_tokens",
    "estimate_tokens",
]
