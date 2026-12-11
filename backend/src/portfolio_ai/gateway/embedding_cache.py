"""A bounded in-process cache for query embeddings.

Query embeddings are deterministic for a fixed local model, so repeating the
same question should not re-run ONNX inference. Document embeddings are not
cached here: they are persisted with the chunks in Postgres and only produced
during ingestion.
"""

from __future__ import annotations

import threading
import time
from collections import OrderedDict
from collections.abc import Sequence
from dataclasses import dataclass

from portfolio_ai.rag.embeddings import EmbeddingProvider


@dataclass(slots=True)
class _Entry:
    vector: list[float]
    expires_at: float


@dataclass(slots=True)
class EmbeddingCacheStats:
    hits: int = 0
    misses: int = 0
    evictions: int = 0

    def as_dict(self) -> dict[str, object]:
        total = self.hits + self.misses
        return {
            "hits": self.hits,
            "misses": self.misses,
            "evictions": self.evictions,
            "hitRate": round(self.hits / total, 4) if total else 0.0,
        }


class CachedEmbeddingProvider:
    """Wrap an embedding provider with an LRU + TTL query cache."""

    def __init__(
        self,
        provider: EmbeddingProvider,
        *,
        max_entries: int = 1024,
        ttl_seconds: int = 86_400,
    ) -> None:
        self._provider = provider
        self.model = provider.model
        self.dimensions = provider.dimensions
        self._max_entries = max(1, max_entries)
        self._ttl = max(1, ttl_seconds)
        self._entries: OrderedDict[tuple[str, str], _Entry] = OrderedDict()
        self._lock = threading.Lock()
        self._stats = EmbeddingCacheStats()

    @property
    def stats(self) -> EmbeddingCacheStats:
        return self._stats

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return self._provider.embed_documents(texts)

    def embed_query(self, text: str) -> list[float]:
        key = (self.model, " ".join(text.split()).lower())
        now = time.monotonic()
        with self._lock:
            entry = self._entries.get(key)
            if entry is not None and entry.expires_at > now:
                self._entries.move_to_end(key)
                self._stats.hits += 1
                return list(entry.vector)
            if entry is not None:
                self._entries.pop(key, None)
        vector = self._provider.embed_query(text)
        with self._lock:
            self._entries[key] = _Entry(vector=list(vector), expires_at=now + self._ttl)
            self._entries.move_to_end(key)
            while len(self._entries) > self._max_entries:
                self._entries.popitem(last=False)
                self._stats.evictions += 1
            self._stats.misses += 1
        return vector

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            stats = self._stats.as_dict()
            stats["entries"] = len(self._entries)
            stats["maxEntries"] = self._max_entries
            stats["ttlSeconds"] = self._ttl
            stats["model"] = self.model
        return stats


__all__ = ["CachedEmbeddingProvider", "EmbeddingCacheStats"]
