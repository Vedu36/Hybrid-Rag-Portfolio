"""Live operations endpoints: trace history, summary, and an SSE feed.

Every route requires the service token. Payloads contain request metadata and
sanitized event attributes only; no prompts, messages, retrieved text, or keys.
"""

from __future__ import annotations

import re
from collections.abc import AsyncIterator
from typing import Annotated, Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse

from portfolio_ai.api.deps import get_ops_store, get_settings, require_service_token
from portfolio_ai.api.sse import encode_sse
from portfolio_ai.config import Settings
from portfolio_ai.observability import TraceStore

router = APIRouter(dependencies=[Depends(require_service_token)])

TraceStoreDep = Annotated[TraceStore, Depends(get_ops_store)]
SettingsDep = Annotated[Settings, Depends(get_settings)]

_TRACE_ID_RE = re.compile(r"^[0-9a-f]{32}$")


def _exporter_snapshot(request: Request) -> dict[str, Any]:
    exporter = getattr(request.app.state, "langfuse_exporter", None)
    if exporter is None:
        return {"enabled": False, "exported": 0, "dropped": 0}
    snapshot = exporter.snapshot()
    return {"enabled": True, **snapshot}


def _summary_payload(request: Request, store: TraceStore) -> dict[str, Any]:
    payload = store.summary()
    payload["langfuse"] = _exporter_snapshot(request)
    return payload


@router.get("/ops/summary")
def ops_summary(request: Request, store: TraceStoreDep) -> dict[str, Any]:
    return _summary_payload(request, store)


@router.get("/ops/traces")
def ops_traces(
    store: TraceStoreDep,
    limit: Annotated[int, Query(ge=1, le=100)] = 50,
) -> dict[str, Any]:
    return {
        "traces": store.list_traces(limit=limit),
        "capacity": store.capacity,
        "count": store.stored_count,
    }


@router.get("/ops/traces/{trace_id}")
def ops_trace(trace_id: str, store: TraceStoreDep) -> dict[str, Any]:
    if not _TRACE_ID_RE.fullmatch(trace_id):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trace not found.")
    trace = store.get(trace_id)
    if trace is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Trace not found.")
    return trace


@router.get("/ops/stream")
async def ops_stream(
    request: Request,
    store: TraceStoreDep,
    settings: SettingsDep,
) -> StreamingResponse:
    async def events() -> AsyncIterator[bytes]:
        subscription = store.subscribe()
        try:
            yield encode_sse({"type": "summary", **_summary_payload(request, store)})
            while True:
                if await request.is_disconnected():
                    break
                try:
                    payload = await subscription.next(timeout=settings.ops_stream_heartbeat_seconds)
                except TimeoutError:
                    yield b": ping\n\n"
                    continue
                yield encode_sse(payload)
        finally:
            subscription.close()

    return StreamingResponse(
        events(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache, no-transform",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )


__all__ = ["router"]
