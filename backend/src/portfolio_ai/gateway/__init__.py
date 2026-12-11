"""LLM gateway building blocks: routing, caching, resilience, and usage.

Modules are intentionally independent. Import the concrete pieces explicitly so
that the cache layer never depends on the provider layer.
"""

from __future__ import annotations

from portfolio_ai.gateway.cache import (
    CacheError,
    CacheRegistry,
    CacheStats,
    InvalidationResult,
    SemanticCache,
    build_cache_registry,
)
from portfolio_ai.gateway.resilience import (
    CircuitBreaker,
    CircuitBreakerRegistry,
    CircuitOpenError,
    CircuitState,
    RetryPolicy,
    retry_async,
)
from portfolio_ai.gateway.routing import (
    ComplexityAssessment,
    ModelRoute,
    ModelRouter,
    classify_complexity,
)
from portfolio_ai.gateway.usage import (
    PriceRates,
    TokenBudgetExceededError,
    UsageLedger,
    estimate_messages_tokens,
    estimate_tokens,
)

__all__ = [
    "CacheError",
    "CacheRegistry",
    "CacheStats",
    "CircuitBreaker",
    "CircuitBreakerRegistry",
    "CircuitOpenError",
    "CircuitState",
    "ComplexityAssessment",
    "InvalidationResult",
    "ModelRoute",
    "ModelRouter",
    "PriceRates",
    "RetryPolicy",
    "SemanticCache",
    "TokenBudgetExceededError",
    "UsageLedger",
    "build_cache_registry",
    "classify_complexity",
    "estimate_messages_tokens",
    "estimate_tokens",
    "retry_async",
]
