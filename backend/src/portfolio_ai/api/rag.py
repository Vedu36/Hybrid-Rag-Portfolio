"""Hybrid RAG routes: status, ingestion, search, chat, and evaluation."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse

from portfolio_ai.api.deps import (
    get_gateway,
    get_rag,
    get_settings,
    require_rag,
    require_service_token,
)
from portfolio_ai.api.sse import encode_sse
from portfolio_ai.config import Settings
from portfolio_ai.llm import LlmGateway, ProviderError
from portfolio_ai.orchestrator import text_pieces
from portfolio_ai.rag.citations import build_citations
from portfolio_ai.rag.evals import EvalDataError, run_rag_evals
from portfolio_ai.rag.models import ChunkRecord
from portfolio_ai.rag.service import IngestionBusyError, RagService, RagServiceError
from portfolio_ai.schemas import (
    ChatRequest,
    RagEvalReport,
    RagIngestRequest,
    RagIngestResponse,
    RagSearchHit,
    RagSearchRequest,
    RagSearchResponse,
    RagStatusResponse,
)

logger = logging.getLogger(__name__)

router = APIRouter(dependencies=[Depends(require_service_token)])

SettingsDep = Annotated[Settings, Depends(get_settings)]
OptionalRagDep = Annotated[RagService | None, Depends(get_rag)]
RagDep = Annotated[RagService, Depends(require_rag)]
GatewayDep = Annotated[LlmGateway, Depends(get_gateway)]


def _hit(chunk: ChunkRecord) -> RagSearchHit:
    return RagSearchHit(
        chunk_id=chunk.id,
        document_id=chunk.document_id,
        document_external_id=chunk.document_external_id,
        title=chunk.title,
        document_title=chunk.document_title,
        source_type=chunk.source_type,
        source_label=chunk.source_label,
        uri=chunk.uri,
        kind=chunk.kind,
        content=chunk.content,
        metadata=chunk.metadata,
        dense_score=chunk.dense_score,
        bm25_score=chunk.bm25_score,
        rrf_score=chunk.rrf_score,
        rerank_score=chunk.rerank_score,
    )


@router.get("/rag/status", response_model=RagStatusResponse)
async def rag_status(service: OptionalRagDep, settings: SettingsDep) -> RagStatusResponse:
    if service is None:
        return RagStatusResponse(
            configured=False,
            reachable=False,
            database_host=None,
            embedding_provider=settings.embedding_provider,
            embedding_model=settings.embedding_model,
            embedding_dimensions=settings.embedding_dimensions,
            sources=[],
            documents=0,
            chunks=0,
            last_runs=[],
        )
    return await service.status()


@router.post("/rag/ingest", response_model=RagIngestResponse)
async def rag_ingest(payload: RagIngestRequest, service: RagDep) -> RagIngestResponse:
    try:
        return await service.start_ingestion(
            payload.sources,
            force=payload.force,
            background=payload.background,
        )
    except IngestionBusyError as exc:
        raise HTTPException(status_code=status.HTTP_409_CONFLICT, detail=str(exc)) from exc
    except RagServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc


@router.post("/rag/search", response_model=RagSearchResponse)
async def rag_search(payload: RagSearchRequest, service: RagDep) -> RagSearchResponse:
    try:
        result = await service.search(
            payload.query,
            filters=payload.filters,
            limit=payload.limit,
        )
    except RagServiceError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return RagSearchResponse(
        query=result.original_query,
        rewritten_query=result.rewritten_query,
        retrieval_mode=result.retrieval_mode,
        rerank_mode=result.rerank_mode,
        hits=[_hit(hit) for hit in result.hits],
        citations=build_citations(result.hits),
        abstained=result.abstained,
        latency_ms=result.latency_ms,
    )


@router.post("/rag/chat")
async def rag_chat(
    payload: ChatRequest,
    request: Request,
    service: RagDep,
    gateway: GatewayDep,
) -> StreamingResponse:
    async def events() -> AsyncIterator[bytes]:
        last_user = next(
            (message for message in reversed(payload.messages) if message.role == "user"),
            None,
        )
        if last_user is None:
            yield encode_sse({"type": "error", "message": "The conversation needs a user message."})
            return
        history = [
            (message.role, message.content)
            for message in payload.messages[:-1]
            if message.role in {"user", "assistant"}
        ]
        try:
            answer = await service.answer(
                last_user.content,
                gateway=gateway,
                history=history,
            )
        except ProviderError as exc:
            yield encode_sse({"type": "error", "message": str(exc)})
            return
        except RagServiceError as exc:
            yield encode_sse({"type": "error", "message": str(exc)})
            return
        except Exception:
            logger.exception("Unhandled RAG chat failure")
            yield encode_sse({"type": "error", "message": "The RAG backend failed unexpectedly."})
            return

        yield encode_sse(
            {
                "type": "meta",
                "retrieved": [hit.id for hit in answer.result.hits],
                "provider": request.app.state.settings.ai_provider,
                "model": answer.model or request.app.state.settings.model,
                "cacheTier": answer.cache_tier,
                "promptTokens": answer.prompt_tokens,
                "completionTokens": answer.completion_tokens,
                "generationLatencyMs": answer.generation_latency_ms,
                "conversationId": payload.conversation_id,
                "contentSource": "hybrid-rag",
                "retrievalMode": answer.result.retrieval_mode,
                "rerankMode": answer.result.rerank_mode,
            }
        )
        for piece in text_pieces(answer.text):
            if await request.is_disconnected():
                return
            yield encode_sse({"type": "delta", "text": piece})
        yield encode_sse(
            {
                "type": "citations",
                "citations": [citation.model_dump(by_alias=True) for citation in answer.citations],
            }
        )
        if answer.abstained:
            yield encode_sse(
                {"type": "abstained", "reason": answer.reason or "insufficient_evidence"}
            )
        yield encode_sse({"type": "done"})

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


@router.post("/rag/reconcile")
async def rag_reconcile(service: RagDep) -> dict[str, object]:
    return await service.reconcile(background=True)


@router.get("/rag/evals", response_model=RagEvalReport)
async def rag_evals(
    service: RagDep,
    gateway: GatewayDep,
    k: Annotated[int, Query(ge=1, le=10)] = 5,
    judge: bool = True,
    generate: bool = True,
) -> RagEvalReport:
    try:
        return await run_rag_evals(service, gateway, k=k, judge=judge, generate=generate)
    except EvalDataError as exc:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=str(exc),
        ) from exc
