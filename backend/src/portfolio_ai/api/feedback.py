"""Visitor feedback collection and aggregate inspection.

Routes require the service token because the public site submits through its own
Next.js proxy. Store failures return a sanitized 503; they never leak database
errors to a visitor.
"""

from __future__ import annotations

from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, status

from portfolio_ai.api.deps import get_settings, require_feedback, require_service_token
from portfolio_ai.config import Settings
from portfolio_ai.feedback import FeedbackStore, FeedbackStoreError, new_entry
from portfolio_ai.observability import record_event
from portfolio_ai.schemas import FeedbackRequest, FeedbackResponse, FeedbackSummaryResponse

router = APIRouter(dependencies=[Depends(require_service_token)])

FeedbackStoreDep = Annotated[FeedbackStore, Depends(require_feedback)]
SettingsDep = Annotated[Settings, Depends(get_settings)]


@router.post("/feedback", response_model=FeedbackResponse, status_code=status.HTTP_201_CREATED)
async def create_feedback(
    payload: FeedbackRequest,
    store: FeedbackStoreDep,
    settings: SettingsDep,
) -> FeedbackResponse:
    entry = new_entry(
        rating=payload.rating,
        reason=payload.reason,
        comment=payload.comment,
        trace_id=payload.trace_id,
        conversation_id=payload.conversation_id,
        prompt_version=settings.prompt_version,
    )
    try:
        await store.add(entry)
    except FeedbackStoreError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc

    record_event(
        "feedback",
        "received",
        "ok",
        rating=entry.rating,
        reason=entry.reason,
        has_comment=bool(entry.comment),
        prompt_version=entry.prompt_version,
    )
    return FeedbackResponse(id=entry.id)


@router.get("/feedback/summary", response_model=FeedbackSummaryResponse)
async def feedback_summary(store: FeedbackStoreDep) -> FeedbackSummaryResponse:
    try:
        payload = await store.summary()
    except FeedbackStoreError as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=str(exc),
        ) from exc
    return FeedbackSummaryResponse.model_validate(payload)


__all__ = ["router"]
