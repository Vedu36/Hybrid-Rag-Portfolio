"""FastAPI dependencies backed by application state."""

from __future__ import annotations

import secrets
from typing import Annotated, Any, cast

from fastapi import Depends, HTTPException, Request, status

from portfolio_ai.agent.memory import MemoryManager
from portfolio_ai.agent.nodes import AgentRuntime
from portfolio_ai.agent.session import (
    COOKIE_NAME,
    SessionError,
    SessionPrincipal,
    SessionSigner,
    parse_authorization,
)
from portfolio_ai.cache import TTLCache
from portfolio_ai.config import Settings
from portfolio_ai.content import ContentStore
from portfolio_ai.feedback import FeedbackStore
from portfolio_ai.llm import LlmGateway
from portfolio_ai.memory import ConversationStore
from portfolio_ai.observability import TraceStore
from portfolio_ai.orchestrator import AssistantOrchestrator
from portfolio_ai.rag.service import RagService
from portfolio_ai.retrieval import RetrievedChunk


def get_settings(request: Request) -> Settings:
    return cast(Settings, request.app.state.settings)


def get_ops_store(request: Request) -> TraceStore:
    store = getattr(request.app.state, "ops", None)
    if not isinstance(store, TraceStore):
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Operations tracing is disabled.",
        )
    return store


def get_content(request: Request) -> ContentStore:
    return cast(ContentStore, request.app.state.content)


def get_cache(request: Request) -> TTLCache[list[RetrievedChunk]]:
    return cast(TTLCache[list[RetrievedChunk]], request.app.state.cache)


def get_memory(request: Request) -> ConversationStore:
    return cast(ConversationStore, request.app.state.memory)


def get_gateway(request: Request) -> LlmGateway:
    return cast(LlmGateway, request.app.state.gateway)


def get_orchestrator(request: Request) -> AssistantOrchestrator:
    return cast(AssistantOrchestrator, request.app.state.orchestrator)


def get_rag(request: Request) -> RagService | None:
    return cast(RagService | None, getattr(request.app.state, "rag", None))


def require_feedback(request: Request) -> FeedbackStore:
    store = getattr(request.app.state, "feedback", None)
    if store is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Visitor feedback is disabled.",
        )
    return cast(FeedbackStore, store)


def require_rag(
    service: Annotated[RagService | None, Depends(get_rag)],
) -> RagService:
    if service is None or not service.configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Hybrid RAG is not configured. Set SUPABASE_DB_URL on the backend.",
        )
    return service


def require_service_token(
    request: Request,
    settings: Annotated[Settings, Depends(get_settings)],
) -> None:
    """Require the shared service token when one is configured.

    An empty SERVICE_TOKEN is only appropriate for local development. The
    deployment documentation requires it in production.
    """
    expected = settings.service_token
    if not expected:
        return
    provided = request.headers.get("x-service-token", "")
    if not provided or not secrets.compare_digest(provided.encode(), expected.encode()):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Unauthorized.")


# --- Agent dependencies ---------------------------------------------------


def get_agent_runtime(request: Request) -> AgentRuntime | None:
    return cast(AgentRuntime | None, getattr(request.app.state, "agent_runtime", None))


def get_agent_graph(request: Request) -> Any:
    return getattr(request.app.state, "agent_graph", None)


def get_agent_signer(request: Request) -> SessionSigner | None:
    return cast(SessionSigner | None, getattr(request.app.state, "agent_signer", None))


def get_agent_memory(request: Request) -> MemoryManager | None:
    return cast(MemoryManager | None, getattr(request.app.state, "agent_memory", None))


def require_agent(
    runtime: Annotated[AgentRuntime | None, Depends(get_agent_runtime)],
) -> AgentRuntime:
    if runtime is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=(
                "Agent orchestration is not configured. Set AGENT_SESSION_SECRET "
                "(32+ characters) on the backend."
            ),
        )
    return runtime


def require_agent_memory(
    memory: Annotated[MemoryManager | None, Depends(get_agent_memory)],
) -> MemoryManager:
    if memory is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Durable agent memory is not configured. Set SUPABASE_DB_URL on the backend.",
        )
    return memory


def require_agent_session(
    request: Request,
    signer: Annotated[SessionSigner | None, Depends(get_agent_signer)],
) -> SessionPrincipal:
    """Derive identity only from a verified signed token, never from the body."""
    if signer is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Agent sessions are not configured.",
        )
    token = request.cookies.get(COOKIE_NAME) or parse_authorization(
        request.headers.get("authorization")
    )
    try:
        return signer.verify(token)
    except SessionError as exc:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="A valid agent session is required.",
        ) from exc
