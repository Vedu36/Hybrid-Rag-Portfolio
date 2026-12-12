"""Streaming chat route."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Annotated

from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse

from portfolio_ai.api.deps import get_orchestrator, require_service_token
from portfolio_ai.api.sse import encode_sse
from portfolio_ai.llm import ProviderError
from portfolio_ai.observability import record_event
from portfolio_ai.observability.sse_events import observe_stream_event
from portfolio_ai.orchestrator import AssistantOrchestrator
from portfolio_ai.schemas import ChatRequest
from portfolio_ai.security import detect_prompt_injection

logger = logging.getLogger(__name__)

router = APIRouter()


@router.post("/chat", dependencies=[Depends(require_service_token)])
async def chat(
    payload: ChatRequest,
    request: Request,
    orchestrator: Annotated[AssistantOrchestrator, Depends(get_orchestrator)],
) -> StreamingResponse:
    async def events() -> AsyncIterator[bytes]:
        last_user = next(
            (message.content for message in reversed(payload.messages) if message.role == "user"),
            "",
        )
        signal = detect_prompt_injection(last_user)
        if signal is not None:
            # Observability only; the prompt still treats the text as untrusted.
            record_event("security", "input", "flagged", signal=signal)
        try:
            async for event in orchestrator.stream(payload):
                if await request.is_disconnected():
                    break
                observe_stream_event(event)
                yield encode_sse(event)
        except ProviderError as exc:
            yield encode_sse({"type": "error", "message": str(exc)})
        except Exception:
            logger.exception("Unhandled chat stream failure")
            yield encode_sse(
                {
                    "type": "error",
                    "message": "The AI backend failed unexpectedly. Check the service logs.",
                }
            )

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )
