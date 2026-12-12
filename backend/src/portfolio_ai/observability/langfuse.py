"""Optional Langfuse export over the public ingestion API.

The exporter subscribes to the in-process trace store and batches sanitized
events. It is disabled unless a host, public key, and secret key are configured,
and it never runs on the request path. Export failures are logged by status code
only and dropped; the demo keeps working without Langfuse or network access.
"""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Mapping
from typing import Any
from uuid import uuid4

import httpx

from portfolio_ai.observability.trace import TraceSubscription

logger = logging.getLogger(__name__)


class LangfuseExporter:
    def __init__(
        self,
        *,
        host: str,
        public_key: str,
        secret_key: str,
        transport: httpx.AsyncBaseTransport | None = None,
        batch_size: int = 20,
        flush_seconds: float = 2.0,
    ) -> None:
        self._endpoint = f"{host.rstrip('/')}/api/public/ingestion"
        self._auth = httpx.BasicAuth(public_key, secret_key)
        self._client = httpx.AsyncClient(
            timeout=httpx.Timeout(10.0),
            transport=transport,
        )
        self._batch_size = max(1, batch_size)
        self._flush_seconds = max(0.5, flush_seconds)
        self._exported = 0
        self._dropped = 0

    def snapshot(self) -> dict[str, object]:
        return {
            "endpoint": self._endpoint.rsplit("/api/", 1)[0],
            "exported": self._exported,
            "dropped": self._dropped,
        }

    async def run(self, subscription: TraceSubscription, *, stop: asyncio.Event) -> None:
        batch: list[dict[str, Any]] = []
        try:
            while not stop.is_set():
                try:
                    payload = await subscription.next(timeout=self._flush_seconds)
                except TimeoutError:
                    if batch:
                        await self._flush(batch)
                        batch = []
                    continue
                item = self._to_item(payload)
                if item is not None:
                    batch.append(item)
                if len(batch) >= self._batch_size:
                    await self._flush(batch)
                    batch = []
            if batch:
                await self._flush(batch)
        except asyncio.CancelledError:
            raise
        finally:
            subscription.close()
            await self._client.aclose()

    async def _flush(self, batch: list[dict[str, Any]]) -> None:
        if not batch:
            return
        try:
            response = await self._client.post(
                self._endpoint,
                json={"batch": batch},
                auth=self._auth,
            )
        except httpx.HTTPError:
            self._dropped += len(batch)
            logger.warning("Langfuse export failed: transport error")
            return
        if response.status_code >= 300:
            self._dropped += len(batch)
            logger.warning("Langfuse export rejected: HTTP %s", response.status_code)
            return
        self._exported += len(batch)

    @staticmethod
    def _to_item(payload: Mapping[str, Any]) -> dict[str, Any] | None:
        kind = payload.get("type")
        if kind == "trace-event":
            trace_id = payload.get("traceId")
            event_id = payload.get("id")
            if not isinstance(trace_id, str) or not isinstance(event_id, str):
                return None
            attributes = payload.get("attributes")
            metadata = dict(attributes) if isinstance(attributes, Mapping) else {}
            metadata["status"] = payload.get("status")
            if payload.get("durationMs") is not None:
                metadata["durationMs"] = payload.get("durationMs")
            status = payload.get("status")
            return {
                "id": uuid4().hex,
                "type": "span-create",
                "timestamp": payload.get("at"),
                "body": {
                    "id": event_id,
                    "traceId": trace_id,
                    "name": f"{payload.get('kind')}.{payload.get('name')}",
                    "startTime": payload.get("at"),
                    "endTime": payload.get("at"),
                    "level": "ERROR" if status == "error" else "DEFAULT",
                    "metadata": metadata,
                },
            }
        if kind == "trace-end":
            trace = payload.get("trace")
            if not isinstance(trace, Mapping):
                return None
            trace_id = trace.get("id")
            if not isinstance(trace_id, str):
                return None
            return {
                "id": uuid4().hex,
                "type": "trace-create",
                "timestamp": trace.get("finishedAt"),
                "body": {
                    "id": trace_id,
                    "name": "request",
                    "metadata": dict(trace),
                },
            }
        return None


__all__ = ["LangfuseExporter"]
