"""Operational endpoints for the gateway, cache, and token usage.

All routes require the service token. Snapshots never include API keys, cache
tokens, request bodies, or visitor questions.
"""

from __future__ import annotations

import re
from typing import Annotated, Any, cast

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, ConfigDict, Field, field_validator

from portfolio_ai.api.deps import get_rag, get_settings, require_service_token
from portfolio_ai.config import Settings
from portfolio_ai.gateway.cache import CacheRegistry
from portfolio_ai.gateway.resilience import CircuitBreakerRegistry
from portfolio_ai.gateway.routing import ModelRouter
from portfolio_ai.gateway.usage import PriceRates, UsageLedger
from portfolio_ai.rag.service import RagService, RagServiceError

protected_router = APIRouter(dependencies=[Depends(require_service_token)])

SettingsDep = Annotated[Settings, Depends(get_settings)]
OptionalRagDep = Annotated[RagService | None, Depends(get_rag)]

_DEPENDENCY_RE = re.compile(r"^(resume|github|github:[A-Za-z0-9_.-]{1,100})$")


class InvalidateRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    dependencies: list[str] = Field(min_length=1, max_length=10)

    @field_validator("dependencies")
    @classmethod
    def _validate_dependencies(cls, value: list[str]) -> list[str]:
        cleaned = [item.strip() for item in value if item.strip()]
        if not cleaned:
            raise ValueError("At least one dependency is required.")
        for dependency in cleaned:
            if not _DEPENDENCY_RE.fullmatch(dependency):
                raise ValueError(f"Unsupported dependency: {dependency!r}.")
        return list(dict.fromkeys(cleaned))


def _state(request: Request) -> Any:
    return request.app.state


@protected_router.get("/gateway/status")
async def gateway_status(
    request: Request,
    settings: SettingsDep,
    rag: OptionalRagDep,
) -> dict[str, Any]:
    state = _state(request)
    registry = cast(CacheRegistry, state.cache_registry)
    usage = cast(UsageLedger, state.usage)
    router = cast(ModelRouter, state.gateway_router)
    breakers = cast(CircuitBreakerRegistry, state.gateway_breakers)
    rates = cast(PriceRates, state.price_rates)
    payload: dict[str, Any] = {
        "provider": settings.ai_provider,
        "model": settings.model,
        "groqConfigured": settings.groq_configured,
        "cacheBackend": registry.backend.name,
        "cacheConfigured": settings.cache_configured,
        "router": router.snapshot(),
        "circuits": breakers.snapshot(),
        "usage": usage.snapshot(rates),
        "webhookConfigured": bool(settings.github_webhook_secret),
        "reconcileIntervalSeconds": settings.rag_reconcile_interval_seconds,
    }
    if rag is not None:
        payload["rag"] = rag.cache_snapshot()
    return payload


@protected_router.get("/cache/health")
async def cache_health(request: Request) -> dict[str, Any]:
    state = _state(request)
    registry = cast(CacheRegistry, state.cache_registry)
    healthy = await registry.health()
    return {
        "healthy": healthy,
        "backend": registry.backend.name,
        "stats": registry.snapshot(),
    }


@protected_router.get("/usage")
async def usage_snapshot(request: Request) -> dict[str, Any]:
    state = _state(request)
    usage = cast(UsageLedger, state.usage)
    rates = cast(PriceRates, state.price_rates)
    return usage.snapshot(rates)


@protected_router.post("/cache/invalidate")
async def invalidate_cache(
    payload: InvalidateRequest,
    rag: OptionalRagDep,
) -> dict[str, Any]:
    if rag is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Hybrid RAG is not configured.",
        )
    try:
        return await rag.invalidate_dependencies(payload.dependencies)
    except RagServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
