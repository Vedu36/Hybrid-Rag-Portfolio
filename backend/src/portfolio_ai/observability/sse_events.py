"""Translate assistant and agent SSE events into sanitized trace events.

Only event types and small metadata are recorded. Text deltas, prompts, answers,
memory contents, and tool payloads never enter the trace store.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any

from portfolio_ai.observability.trace import mark_error, record_event


def _count(value: object) -> int | None:
    return len(value) if isinstance(value, list) else None


def observe_stream_event(event: Mapping[str, Any]) -> None:
    kind = event.get("type")
    if kind == "meta":
        _observe_meta(event)
        return
    if kind == "citations":
        citations = event.get("citations")
        count = _count(citations)
        if count is not None:
            record_event("verification", "citations", citations=count)
        return
    if kind == "route":
        record_event(
            "agent",
            "route",
            intent=event.get("intent"),
            route=event.get("route"),
            specialist=event.get("specialist"),
            confidence=event.get("confidence"),
        )
        return
    if kind == "tool":
        ok = event.get("ok") is True
        record_event(
            "tool",
            str(event.get("name") or "tool"),
            "ok" if ok else "error",
            duration_ms=_as_int(event.get("latencyMs")),
            reason=event.get("error") if not ok else None,
        )
        return
    if kind == "approval_request":
        record_event(
            "approval",
            "requested",
            status="pending",
            action=event.get("action"),
            count=event.get("count"),
        )
        return
    if kind == "interrupted":
        record_event("approval", "waiting", status="pending")
        return
    if kind == "abstained":
        record_event("retrieval", "abstained", reason=event.get("reason"))
        return
    if kind == "error":
        message = str(event.get("message") or "stream failed")
        record_event("error", "stream", "error", reason=message)
        mark_error(message)


def _observe_meta(event: Mapping[str, Any]) -> None:
    retrieved = event.get("retrieved")
    hit_count = _count(retrieved)
    mode = event.get("retrievalMode")
    if hit_count is not None or mode is not None:
        record_event(
            "retrieval",
            "turn",
            hits=hit_count,
            retrieval_mode=mode,
            rerank_mode=event.get("rerankMode"),
            prompt_version=event.get("promptVersion"),
        )
    if event.get("cacheTier") is not None:
        record_event("cache", "completion", status=str(event["cacheTier"]))
    if event.get("contentSource") is not None:
        record_event("request", "turn", status="ok")


def _as_int(value: object) -> int | None:
    return value if isinstance(value, int) and not isinstance(value, bool) else None


__all__ = ["observe_stream_event"]
