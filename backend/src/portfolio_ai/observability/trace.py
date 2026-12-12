"""Bounded in-process trace store and request-scoped tracing helpers.

The store keeps a small, fixed-size history of request traces so the admin
console can reconstruct a completed request after a reload, and fans events out
to live subscribers (the SSE endpoint and the optional Langfuse exporter).

Tracing is best-effort: no request ever fails because a trace could not be
recorded. Attributes are sanitized before storage.
"""

from __future__ import annotations

import asyncio
import threading
from collections import OrderedDict, deque
from collections.abc import Iterator, Mapping
from contextlib import contextmanager, suppress
from contextvars import ContextVar, Token
from dataclasses import dataclass, field
from datetime import UTC, datetime
from time import perf_counter
from typing import Any
from uuid import uuid4

from portfolio_ai.observability.redaction import TraceValue, sanitize_attributes


def _now() -> str:
    return datetime.now(tz=UTC).isoformat(timespec="milliseconds")


def _percentile(values: list[int], fraction: float) -> int | None:
    if not values:
        return None
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, int(fraction * len(ordered)) - 1))
    return ordered[index]


@dataclass(frozen=True, slots=True)
class TraceEvent:
    trace_id: str
    seq: int
    kind: str
    name: str
    status: str
    at: str
    duration_ms: int | None
    attributes: dict[str, TraceValue]

    @property
    def id(self) -> str:
        return f"{self.trace_id}-{self.seq}"

    def as_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "traceId": self.trace_id,
            "seq": self.seq,
            "kind": self.kind,
            "name": self.name,
            "status": self.status,
            "at": self.at,
            "durationMs": self.duration_ms,
            "attributes": dict(self.attributes),
        }


@dataclass(slots=True)
class TraceRecord:
    id: str
    method: str
    path: str
    started_at: str
    finished_at: str | None = None
    status_code: int | None = None
    error: str | None = None
    events: list[TraceEvent] = field(default_factory=list)

    @property
    def duration_ms(self) -> int | None:
        if self.finished_at is None:
            return None
        try:
            started = datetime.fromisoformat(self.started_at)
            finished = datetime.fromisoformat(self.finished_at)
        except ValueError:
            return None
        return max(0, round((finished - started).total_seconds() * 1000))

    def summary(self) -> dict[str, Any]:
        kinds: dict[str, int] = {}
        for event in self.events:
            kinds[event.kind] = kinds.get(event.kind, 0) + 1
        return {
            "id": self.id,
            "method": self.method,
            "path": self.path,
            "startedAt": self.started_at,
            "finishedAt": self.finished_at,
            "statusCode": self.status_code,
            "durationMs": self.duration_ms,
            "error": self.error,
            "eventCount": len(self.events),
            "eventKinds": dict(sorted(kinds.items())),
        }

    def as_dict(self) -> dict[str, Any]:
        return {**self.summary(), "events": [event.as_dict() for event in self.events]}


@dataclass(frozen=True, slots=True)
class TraceHandle:
    store: TraceStore
    trace_id: str


class TraceSubscription:
    """A single live subscriber queue with explicit cleanup."""

    def __init__(
        self,
        store: TraceStore,
        key: int,
        queue: asyncio.Queue[dict[str, Any]],
    ) -> None:
        self._store = store
        self._key = key
        self._queue = queue
        self._closed = False

    async def next(self, timeout: float | None = None) -> dict[str, Any]:
        if timeout is None:
            return await self._queue.get()
        return await asyncio.wait_for(self._queue.get(), timeout=timeout)

    def close(self) -> None:
        if self._closed:
            return
        self._closed = True
        self._store.unsubscribe(self._key)

    def __enter__(self) -> TraceSubscription:
        return self

    def __exit__(self, *_args: object) -> None:
        self.close()


class TraceStore:
    """Thread-aware ring buffer of request traces with live fan-out."""

    def __init__(
        self,
        *,
        capacity: int = 200,
        max_events_per_trace: int = 200,
        subscriber_queue_size: int = 256,
    ) -> None:
        self._capacity = max(1, capacity)
        self._max_events = max(1, max_events_per_trace)
        self._subscriber_queue_size = max(1, subscriber_queue_size)
        self._traces: OrderedDict[str, TraceRecord] = OrderedDict()
        self._subscribers: dict[int, asyncio.Queue[dict[str, Any]]] = {}
        self._next_key = 0
        self._lock = threading.Lock()
        self._loop: asyncio.AbstractEventLoop | None = None
        self._started_at = _now()
        self._dropped = 0

    # --- lifecycle ---------------------------------------------------------

    def begin(self, *, method: str, path: str) -> str:
        trace_id = uuid4().hex
        with self._lock:
            try:
                self._loop = asyncio.get_running_loop()
            except RuntimeError:
                self._loop = None
            self._traces[trace_id] = TraceRecord(
                id=trace_id,
                method=method[:12],
                path=path[:300],
                started_at=_now(),
            )
            while len(self._traces) > self._capacity:
                _old_id, old = self._traces.popitem(last=False)
                self._dropped += len(old.events)
        return trace_id

    def finish(
        self,
        trace_id: str,
        *,
        status_code: int | None,
        error: str | None = None,
    ) -> None:
        with self._lock:
            trace = self._traces.get(trace_id)
            if trace is None:
                return
            trace.status_code = status_code
            trace.finished_at = _now()
            if error is not None:
                trace.error = error[:200]
        if trace is not None:
            self._publish({"type": "trace-end", "trace": trace.summary()})

    def mark_error(self, trace_id: str, reason: str) -> None:
        with self._lock:
            trace = self._traces.get(trace_id)
            if trace is None:
                return
            trace.error = reason[:200]

    # --- recording ---------------------------------------------------------

    def append(
        self,
        trace_id: str,
        *,
        kind: str,
        name: str,
        status: str = "ok",
        duration_ms: int | None = None,
        attributes: Mapping[str, object] | None = None,
    ) -> TraceEvent | None:
        with self._lock:
            trace = self._traces.get(trace_id)
            if trace is None or len(trace.events) >= self._max_events:
                return None
            event = TraceEvent(
                trace_id=trace_id,
                seq=len(trace.events) + 1,
                kind=kind[:40],
                name=name[:80],
                status=status[:24],
                at=_now(),
                duration_ms=duration_ms,
                attributes=sanitize_attributes(attributes or {}),
            )
            trace.events.append(event)
        self._publish({"type": "trace-event", **event.as_dict()})
        return event

    def _publish(self, payload: dict[str, Any]) -> None:
        with self._lock:
            queues = list(self._subscribers.values())
            loop = self._loop
        if not queues:
            return
        try:
            current = asyncio.get_running_loop()
        except RuntimeError:
            current = None
        if current is None or current is not loop:
            return
        for queue in queues:
            if queue.full():
                with suppress(asyncio.QueueEmpty):
                    queue.get_nowait()
            queue.put_nowait(payload)

    # --- queries -----------------------------------------------------------

    @property
    def capacity(self) -> int:
        return self._capacity

    @property
    def stored_count(self) -> int:
        with self._lock:
            return len(self._traces)

    def get(self, trace_id: str) -> dict[str, Any] | None:
        with self._lock:
            trace = self._traces.get(trace_id)
            return trace.as_dict() if trace is not None else None

    def list_traces(self, *, limit: int = 50) -> list[dict[str, Any]]:
        with self._lock:
            traces = list(self._traces.values())
        return [trace.summary() for trace in reversed(traces[-limit:])]

    def summary(self, *, error_limit: int = 5) -> dict[str, Any]:
        with self._lock:
            traces = list(self._traces.values())
            dropped = self._dropped
        durations = [duration for trace in traces if (duration := trace.duration_ms) is not None]
        kinds: dict[str, int] = {}
        statuses: dict[str, int] = {}
        errors: deque[dict[str, Any]] = deque(maxlen=error_limit)
        for trace in traces:
            for event in trace.events:
                kinds[event.kind] = kinds.get(event.kind, 0) + 1
                statuses[event.status] = statuses.get(event.status, 0) + 1
                if event.status == "error":
                    errors.append(
                        {
                            "traceId": trace.id,
                            "kind": event.kind,
                            "name": event.name,
                            "at": event.at,
                            "reason": event.attributes.get("reason"),
                        }
                    )
        return {
            "generatedAt": _now(),
            "startedAt": self._started_at,
            "capacity": self._capacity,
            "storedTraces": len(traces),
            "droppedEvents": dropped,
            "eventsByKind": dict(sorted(kinds.items())),
            "eventsByStatus": dict(sorted(statuses.items())),
            "latencyMs": {
                "p50": _percentile(durations, 0.50),
                "p95": _percentile(durations, 0.95),
                "max": max(durations) if durations else None,
                "sampleSize": len(durations),
            },
            "recentErrors": list(errors),
        }

    # --- subscriptions -----------------------------------------------------

    def subscribe(self) -> TraceSubscription:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=self._subscriber_queue_size)
        with self._lock:
            key = self._next_key
            self._next_key += 1
            self._subscribers[key] = queue
        return TraceSubscription(self, key, queue)

    def unsubscribe(self, key: int) -> None:
        with self._lock:
            self._subscribers.pop(key, None)


_CURRENT: ContextVar[TraceHandle | None] = ContextVar("portfolio_trace", default=None)


def bind(store: TraceStore, trace_id: str) -> Token[TraceHandle | None]:
    return _CURRENT.set(TraceHandle(store=store, trace_id=trace_id))


def unbind(token: Token[TraceHandle | None]) -> None:
    _CURRENT.reset(token)


def current() -> TraceHandle | None:
    return _CURRENT.get()


def record_event(
    kind: str,
    name: str,
    status: str = "ok",
    *,
    duration_ms: int | None = None,
    **attributes: object,
) -> TraceEvent | None:
    """Record an event on the active request trace, if any."""
    handle = _CURRENT.get()
    if handle is None:
        return None
    return handle.store.append(
        handle.trace_id,
        kind=kind,
        name=name,
        status=status,
        duration_ms=duration_ms,
        attributes=attributes,
    )


def mark_error(reason: str) -> None:
    handle = _CURRENT.get()
    if handle is None:
        return
    handle.store.mark_error(handle.trace_id, reason)


@contextmanager
def trace_span(
    kind: str,
    name: str,
    **attributes: object,
) -> Iterator[None]:
    """Record a timed span, or do nothing outside a request trace."""
    handle = _CURRENT.get()
    if handle is None:
        yield
        return
    started = perf_counter()
    try:
        yield
    except Exception as exc:
        handle.store.append(
            handle.trace_id,
            kind=kind,
            name=name,
            status="error",
            duration_ms=round((perf_counter() - started) * 1000),
            attributes={**attributes, "reason": type(exc).__name__},
        )
        raise
    else:
        handle.store.append(
            handle.trace_id,
            kind=kind,
            name=name,
            status="ok",
            duration_ms=round((perf_counter() - started) * 1000),
            attributes=attributes,
        )


__all__ = [
    "TraceEvent",
    "TraceHandle",
    "TraceRecord",
    "TraceStore",
    "TraceSubscription",
    "bind",
    "current",
    "mark_error",
    "record_event",
    "trace_span",
    "unbind",
]
