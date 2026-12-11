"""Health, status, diagnostics, content, and evaluation routes."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Request, status

from portfolio_ai.api.deps import (
    get_cache,
    get_content,
    get_gateway,
    get_memory,
    get_orchestrator,
    get_settings,
    require_service_token,
)
from portfolio_ai.cache import TTLCache
from portfolio_ai.config import Settings
from portfolio_ai.content import ContentStore, ContentStoreError
from portfolio_ai.evals import run_retrieval_evals
from portfolio_ai.llm import LlmGateway
from portfolio_ai.memory import ConversationStore
from portfolio_ai.orchestrator import AssistantOrchestrator
from portfolio_ai.retrieval import RetrievedChunk
from portfolio_ai.schemas import (
    ContentResponse,
    DiagnosticsRequest,
    DiagnosticsResponse,
    HealthResponse,
    IngestRequest,
    ProviderHealth,
    ProviderStatus,
    RetrievalEvalReport,
)

public_router = APIRouter()
protected_router = APIRouter(dependencies=[Depends(require_service_token)])

ContentDep = Annotated[ContentStore, Depends(get_content)]
SettingsDep = Annotated[Settings, Depends(get_settings)]
CacheDep = Annotated[TTLCache[list[RetrievedChunk]], Depends(get_cache)]
MemoryDep = Annotated[ConversationStore, Depends(get_memory)]
GatewayDep = Annotated[LlmGateway, Depends(get_gateway)]
OrchestratorDep = Annotated[AssistantOrchestrator, Depends(get_orchestrator)]


def _now() -> str:
    return datetime.now(tz=UTC).isoformat()


@public_router.get("/health", response_model=HealthResponse)
def health(content: ContentDep, settings: SettingsDep) -> HealthResponse:
    return HealthResponse(
        ok=True,
        service=settings.app_name,
        environment=settings.environment,
        content=content.summary(),
        provider=ProviderHealth(
            configured=True,
            provider=settings.ai_provider,
            model=settings.model,
            host=settings.public_provider_host(),
            is_local=settings.provider_is_local,
            key_configured=bool(settings.ai_api_key),
            content_loaded=True,
        ),
        timestamp=_now(),
    )


@public_router.get("/status", response_model=ProviderStatus)
def service_status(
    content: ContentDep,
    settings: SettingsDep,
    cache: CacheDep,
    memory: MemoryDep,
) -> ProviderStatus:
    return ProviderStatus(
        configured=True,
        provider=settings.ai_provider,
        model=settings.model,
        host=settings.public_provider_host(),
        is_local=settings.provider_is_local,
        key_configured=bool(settings.ai_api_key),
        content_loaded=content.summary().loaded,
        retrieval_limit=settings.retrieval_limit,
        memory_conversations=memory.count,
        cache_entries=len(cache),
    )


@protected_router.post("/diagnostics", response_model=DiagnosticsResponse)
async def diagnostics(
    payload: DiagnosticsRequest,
    gateway: GatewayDep,
    content: ContentDep,
) -> DiagnosticsResponse:
    ai = await gateway.probe() if payload.action in {"ai", "all"} else None
    summary = content.summary() if payload.action in {"content", "all"} else None
    return DiagnosticsResponse(ai=ai, content=summary, ran_at=_now())


@protected_router.get("/content", response_model=ContentResponse)
def content_catalog(content: ContentDep) -> ContentResponse:
    return ContentResponse(summary=content.summary(), catalog=content.catalog())


@protected_router.post("/content/ingest", response_model=ContentResponse)
async def ingest_content(
    payload: IngestRequest,
    request: Request,
    settings: SettingsDep,
    orchestrator: OrchestratorDep,
) -> ContentResponse:
    try:
        if payload.source == "url":
            if not settings.content_source_url:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail="CONTENT_SOURCE_URL is not configured.",
                )
            store = await ContentStore.from_url(settings.content_source_url)
        else:
            store = ContentStore.from_file(settings.content_file)
    except ContentStoreError as exc:
        raise HTTPException(
            status_code=status.HTTP_502_BAD_GATEWAY,
            detail=str(exc),
        ) from exc

    request.app.state.content = store
    orchestrator.reload(store)
    return ContentResponse(summary=store.summary(), catalog=store.catalog())


@protected_router.get("/evals/retrieval", response_model=RetrievalEvalReport)
def retrieval_evals(content: ContentDep, settings: SettingsDep) -> RetrievalEvalReport:
    return run_retrieval_evals(content, limit=settings.retrieval_limit)
