"""Agent session, chat, resume, and memory endpoints.

Identity comes only from the backend-signed cookie (or a bearer token carrying the
same signed value). No route reads ``session_id`` or ``user_id`` from a request
body, and every memory and checkpoint operation is bound to the verified session.
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from typing import Annotated, Any, Literal
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response, status
from fastapi.responses import StreamingResponse
from langgraph.types import Command

from portfolio_ai.agent.memory import MemoryError, MemoryItem, MemoryStorageError
from portfolio_ai.agent.safety import AccessControl, AccessDeniedError
from portfolio_ai.agent.session import (
    COOKIE_NAME,
    SessionError,
    SessionPrincipal,
    SessionSigner,
)
from portfolio_ai.agent.state import Message, empty_state
from portfolio_ai.api import deps
from portfolio_ai.api.sse import encode_sse
from portfolio_ai.config import Settings
from portfolio_ai.llm import ProviderError
from portfolio_ai.observability import record_event
from portfolio_ai.observability.sse_events import observe_stream_event
from portfolio_ai.schemas import (
    AgentChatRequest,
    AgentMemoryItem,
    AgentMemoryListResponse,
    AgentMemoryUpdateRequest,
    AgentMemoryWriteRequest,
    AgentResumeRequest,
    AgentResumeResponse,
    AgentSessionResponse,
)
from portfolio_ai.security import detect_prompt_injection

logger = logging.getLogger(__name__)

router = APIRouter()
admin_router = APIRouter(dependencies=[Depends(deps.require_service_token)])


def _config(
    principal: SessionPrincipal,
    conversation_id: str | None,
    max_steps: int,
) -> dict[str, Any]:
    thread_id = AccessControl.thread_id_for(principal.session_id, conversation_id)
    return {
        "configurable": {"thread_id": thread_id},
        "recursion_limit": max_steps,
    }


def _initial_state(
    principal: SessionPrincipal,
    conversation_id: str | None,
    question: str,
) -> dict[str, object]:
    state = empty_state()
    state.update(
        {
            "session_id": principal.session_id,
            "principal": principal.kind,
            "thread_id": AccessControl.thread_id_for(principal.session_id, conversation_id),
            "question": question,
            "messages": [Message(role="user", content=question)],
        }
    )
    return dict(state)


def _item(item: MemoryItem) -> AgentMemoryItem:
    return AgentMemoryItem(
        id=item.id,
        tier=item.tier,
        kind=item.kind,
        content=item.content,
        confidence=item.confidence,
        status=item.status,
        created_at=item.created_at,
        updated_at=item.updated_at,
    )


@router.post("/agent/session", response_model=AgentSessionResponse)
def create_session(
    request: Request,
    response: Response,
    signer: Annotated[SessionSigner | None, Depends(deps.get_agent_signer)],
    settings: Annotated[Settings, Depends(deps.get_settings)],
    _: Annotated[object, Depends(deps.require_agent)],
) -> AgentSessionResponse:
    """Mint or refresh the visitor's signed session cookie."""
    if signer is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Agent sessions are not configured.",
        )
    existing: str | None = None
    token = request.cookies.get(COOKIE_NAME)
    if token:
        try:
            existing = signer.verify(token).session_id
        except SessionError:
            existing = None
    minted = signer.mint(session_id=existing)
    response.set_cookie(
        key=COOKIE_NAME,
        value=minted.token,
        httponly=True,
        samesite="lax",
        secure=settings.agent_cookie_secure,
        path="/",
        max_age=settings.agent_session_ttl_seconds,
    )
    return AgentSessionResponse(
        session_id=minted.principal.session_id,
        kind="visitor",
        expires_at=minted.principal.expires_at,
    )


@router.post("/agent/chat")
async def chat(
    payload: AgentChatRequest,
    request: Request,
    principal: Annotated[SessionPrincipal, Depends(deps.require_agent_session)],
    graph: Annotated[Any, Depends(deps.get_agent_graph)],
    settings: Annotated[Settings, Depends(deps.get_settings)],
) -> StreamingResponse:
    if graph is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Agent orchestration is not configured.",
        )
    question = payload.messages[-1].content
    config = _config(principal, payload.conversation_id, settings.agent_max_graph_steps)
    input_state = _initial_state(principal, payload.conversation_id, question)

    async def events() -> AsyncIterator[bytes]:
        signal = detect_prompt_injection(question)
        if signal is not None:
            record_event("security", "input", "flagged", signal=signal)
        meta = {
            "type": "meta",
            "threadId": config["configurable"]["thread_id"],
            "conversationId": payload.conversation_id,
        }
        observe_stream_event(meta)
        yield encode_sse(meta)
        try:
            # A pending approval blocks a new turn on the same conversation.
            snapshot = await graph.aget_state(config)
            if getattr(snapshot, "next", None):
                waiting = {
                    "type": "interrupted",
                    "next": list(snapshot.next),
                    "approvalId": _pending_approval_id(snapshot),
                }
                observe_stream_event(waiting)
                yield encode_sse(waiting)
                return
            async for chunk in graph.astream(
                input_state,
                config=config,
                stream_mode="custom",
            ):
                if await request.is_disconnected():
                    return
                if isinstance(chunk, dict):
                    observe_stream_event(chunk)
                    yield encode_sse(chunk)
            snapshot = await graph.aget_state(config)
            if snapshot.next:
                waiting = {
                    "type": "interrupted",
                    "next": list(snapshot.next),
                    "approvalId": _pending_approval_id(snapshot),
                }
                observe_stream_event(waiting)
                yield encode_sse(waiting)
        except ProviderError as exc:
            error = {"type": "error", "message": str(exc)}
            observe_stream_event(error)
            yield encode_sse(error)
        except Exception:
            logger.exception("Agent chat failed")
            error = {
                "type": "error",
                "message": "The agent failed to complete this turn.",
            }
            observe_stream_event(error)
            yield encode_sse(error)
        finally:
            yield encode_sse({"type": "done"})

    return StreamingResponse(events(), media_type="text/event-stream")


def _pending_approval_id(snapshot: Any) -> str | None:
    for task in getattr(snapshot, "tasks", ()) or ():
        for item in getattr(task, "interrupts", ()) or ():
            value = getattr(item, "value", None)
            if isinstance(value, dict):
                approval = value.get("approvalId")
                if isinstance(approval, str):
                    return approval
    return None


@router.post("/agent/resume", response_model=AgentResumeResponse)
async def resume(
    payload: AgentResumeRequest,
    principal: Annotated[SessionPrincipal, Depends(deps.require_agent_session)],
    graph: Annotated[Any, Depends(deps.get_agent_graph)],
    settings: Annotated[Settings, Depends(deps.get_settings)],
) -> AgentResumeResponse:
    if graph is None:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Agent orchestration is not configured.",
        )
    thread_id = AccessControl.thread_id_for(principal.session_id, payload.conversation_id)
    try:
        AccessControl.assert_thread_owned(principal, thread_id)
    except AccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail=str(exc)) from exc
    config = _config(principal, payload.conversation_id, settings.agent_max_graph_steps)

    snapshot = await graph.aget_state(config)
    values = getattr(snapshot, "values", {}) or {}
    if values.get("session_id") != principal.session_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The session does not own this checkpoint.",
        )

    pending = values.get("pending_approval")
    if isinstance(pending, dict):
        if pending.get("approval_id") != payload.approval_id:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="The approval id does not match this checkpoint.",
            )
        if pending.get("status") in {"completed", "denied"}:
            detail = pending.get("detail")
            answer = str(detail.get("answer", "")) if isinstance(detail, dict) else ""
            return AgentResumeResponse(
                status=_resume_status(pending.get("status")),
                answer=answer,
                replayed=True,
            )

    if not getattr(snapshot, "next", None):
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="This conversation is not waiting for approval.",
        )

    pending_id = _pending_approval_id(snapshot)
    if pending_id is None or pending_id != payload.approval_id:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="The approval id does not match the interrupted operation.",
        )

    result = await graph.ainvoke(
        Command(
            resume={
                "approved": payload.approved,
                "approval_id": payload.approval_id,
            }
        ),
        config=config,
    )
    approval = result.get("pending_approval") if isinstance(result, dict) else None
    if not isinstance(approval, dict):
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="The resumed operation did not record an outcome.",
        )
    detail = approval.get("detail")
    answer = str(detail.get("answer", "")) if isinstance(detail, dict) else ""
    return AgentResumeResponse(
        status=_resume_status(approval.get("status")),
        answer=answer,
        replayed=False,
    )


def _resume_status(value: object) -> Literal["completed", "denied"]:
    return "completed" if value == "completed" else "denied"


# --- Visitor memory -------------------------------------------------------


def _memory_http_error(exc: MemoryError) -> HTTPException:
    if isinstance(exc, MemoryStorageError):
        return HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Durable memory is temporarily unavailable.",
        )
    return HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail=str(exc))


@router.get("/agent/memory", response_model=AgentMemoryListResponse)
async def list_memory(
    principal: Annotated[SessionPrincipal, Depends(deps.require_agent_session)],
    memory: Annotated[Any, Depends(deps.require_agent_memory)],
    tier: Annotated[str | None, Query(pattern="^(semantic|episodic)$")] = None,
    status_filter: Annotated[str, Query(alias="status", pattern="^(active|archived|deleted)$")] = (
        "active"
    ),
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AgentMemoryListResponse:
    try:
        items = await memory.list_items(
            principal,
            tier=tier,
            status=status_filter,
            limit=limit,
        )
    except MemoryError as exc:
        raise _memory_http_error(exc) from exc
    return AgentMemoryListResponse(items=[_item(item) for item in items], count=len(items))


@router.post("/agent/memory", response_model=AgentMemoryItem, status_code=201)
async def write_memory(
    payload: AgentMemoryWriteRequest,
    principal: Annotated[SessionPrincipal, Depends(deps.require_agent_session)],
    memory: Annotated[Any, Depends(deps.require_agent_memory)],
) -> AgentMemoryItem:
    try:
        item = await memory.remember(
            principal,
            content=payload.content,
            tier=payload.tier,
            kind=payload.kind,
            confidence=payload.confidence,
            dedup_key=payload.dedup_key,
        )
    except MemoryError as exc:
        raise _memory_http_error(exc) from exc
    return _item(item)


@router.patch("/agent/memory/{item_id}", response_model=AgentMemoryItem)
async def update_memory(
    item_id: UUID,
    payload: AgentMemoryUpdateRequest,
    principal: Annotated[SessionPrincipal, Depends(deps.require_agent_session)],
    memory: Annotated[Any, Depends(deps.require_agent_memory)],
) -> AgentMemoryItem:
    try:
        item = await memory.update_item(
            principal,
            str(item_id),
            content=payload.content,
            confidence=payload.confidence,
        )
    except AccessDeniedError as exc:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail=str(exc)) from exc
    except MemoryError as exc:
        raise _memory_http_error(exc) from exc
    return _item(item)


@router.delete("/agent/memory/{item_id}")
async def delete_memory(
    item_id: UUID,
    principal: Annotated[SessionPrincipal, Depends(deps.require_agent_session)],
    memory: Annotated[Any, Depends(deps.require_agent_memory)],
) -> dict[str, bool]:
    try:
        deleted = await memory.forget(principal, str(item_id))
    except MemoryError as exc:
        raise _memory_http_error(exc) from exc
    return {"deleted": deleted}


# --- Admin (service token only) ------------------------------------------


@admin_router.get(
    "/agent/admin/sessions/{session_id}/memory",
    response_model=AgentMemoryListResponse,
)
async def admin_list_memory(
    session_id: UUID,
    memory: Annotated[Any, Depends(deps.require_agent_memory)],
    tier: Annotated[str | None, Query(pattern="^(semantic|episodic)$")] = None,
    limit: Annotated[int, Query(ge=1, le=200)] = 50,
) -> AgentMemoryListResponse:
    principal = SessionPrincipal.from_state(str(session_id), "admin")
    try:
        items = await memory.list_items(principal, tier=tier, limit=limit)
    except MemoryError as exc:
        raise _memory_http_error(exc) from exc
    return AgentMemoryListResponse(items=[_item(item) for item in items], count=len(items))


__all__ = ["admin_router", "router"]
