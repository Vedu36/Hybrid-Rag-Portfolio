"""Knowledge versions used to make cache keys and stale reads impossible.

A version has two parts:

* a database digest over every indexed source: its last ingestion timestamp,
  document count, and chunk count;
* a process-local generation counter that increments after every invalidation.

The database digest changes when ingestion writes new content. The generation
counter changes even when a distributed cache deletion fails, so a cached answer
from before the change can never be matched again. Cache lookups also compare
the stored version explicitly before returning a value.
"""

from __future__ import annotations

import asyncio
import threading
import time
from collections.abc import Sequence

from portfolio_ai.gateway.cache import CacheRegistry, InvalidationResult

DEFAULT_VERSION_TTL_SECONDS = 5.0


class KnowledgeVersionTracker:
    def __init__(
        self,
        *,
        repository: object | None = None,
        registry: CacheRegistry | None = None,
        ttl_seconds: float = DEFAULT_VERSION_TTL_SECONDS,
    ) -> None:
        self._repository = repository
        self._registry = registry
        self._ttl = ttl_seconds
        self._lock = threading.Lock()
        self._cached_at = 0.0
        self._cached_db = "no-database"
        self._generation = 0
        self.last_invalidation: InvalidationResult | None = None

    def _read_db_version(self) -> str:
        if self._repository is None:
            return "no-database"
        reader = getattr(self._repository, "knowledge_version", None)
        if reader is None:
            return "no-database"
        try:
            return str(reader())
        except Exception:
            # A transient database failure must not crash request handling. The
            # version regresses to a sentinel, which only lowers the hit rate.
            return "unavailable"

    def current(self) -> str:
        now = time.monotonic()
        with self._lock:
            if now - self._cached_at >= self._ttl:
                self._cached_db = self._read_db_version()
                self._cached_at = now
            return f"{self._cached_db}:{self._generation}"

    async def current_async(self) -> str:
        return await asyncio.to_thread(self.current)

    async def bump(self, dependencies: Sequence[str] = ()) -> InvalidationResult | None:
        """Advance the generation and invalidate dependent keys.

        The generation advances before invalidation. Even if Redis deletion is
        partial, previously cached values carry the old generation and cannot be
        served again.
        """
        with self._lock:
            self._generation += 1
            self._cached_at = 0.0
        if self._registry is None:
            return None
        result = await self._registry.invalidate(dependencies)
        self.last_invalidation = result
        return result

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return {
                "generation": self._generation,
                "databaseVersion": self._cached_db,
                "cachedAtMonotonicSeconds": round(self._cached_at, 3),
                "ttlSeconds": self._ttl,
            }


__all__ = ["DEFAULT_VERSION_TTL_SECONDS", "KnowledgeVersionTracker"]
