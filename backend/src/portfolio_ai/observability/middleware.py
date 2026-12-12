"""Pure ASGI middleware that opens one bounded trace per request.

Only API requests are traced. Health, status, and operations routes are excluded
so the console cannot trace itself into a loop. The trace id is returned in the
``X-Trace-Id`` response header and exposed on ``request.state.trace_id``.
"""

from __future__ import annotations

from starlette.datastructures import MutableHeaders
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from portfolio_ai.observability.trace import (
    TraceStore,
    bind,
    record_event,
    unbind,
)

_SKIP_PREFIXES = ("/v1/ops", "/v1/health", "/v1/status")
_SKIP_METHODS = frozenset({"OPTIONS", "HEAD"})


class TraceMiddleware:
    def __init__(self, app: ASGIApp, *, store: TraceStore) -> None:
        self.app = app
        self.store = store

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http" or not self._should_trace(scope):
            await self.app(scope, receive, send)
            return

        method = str(scope.get("method", "GET"))
        path = str(scope.get("path", ""))
        trace_id = self.store.begin(method=method, path=path)
        state = scope.get("state")
        if not isinstance(state, dict):
            state = {}
            scope["state"] = state
        state["trace_id"] = trace_id
        token = bind(self.store, trace_id)
        status_code: int | None = None
        error: str | None = None

        async def send_with_trace(message: Message) -> None:
            nonlocal status_code
            if message["type"] == "http.response.start":
                status_code = int(message["status"])
                headers = MutableHeaders(scope=message)
                headers["X-Trace-Id"] = trace_id
            await send(message)

        try:
            await self.app(scope, receive, send_with_trace)
        except Exception as exc:
            error = f"{type(exc).__name__}: request failed"
            record_event("error", "request", "error", reason=type(exc).__name__)
            raise
        finally:
            self.store.finish(trace_id, status_code=status_code, error=error)
            unbind(token)

    @staticmethod
    def _should_trace(scope: Scope) -> bool:
        if str(scope.get("method", "GET")) in _SKIP_METHODS:
            return False
        path = str(scope.get("path", ""))
        if not path.startswith("/v1/"):
            return False
        return not any(path.startswith(prefix) for prefix in _SKIP_PREFIXES)


__all__ = ["TraceMiddleware"]
