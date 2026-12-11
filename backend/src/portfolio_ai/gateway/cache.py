"""Version-aware, dependency-tracked caching for the LLM gateway.

The cache backend is Upstash Redis over its REST API when credentials are
configured, with an in-process fallback so local-first development never needs
a cloud service. Keys always embed a knowledge version; invalidation deletes
both the dependent keys and their dependency sets.

All backend methods are async. The Upstash implementation uses ``httpx`` and
raises sanitized ``CacheError`` values that never contain the REST token.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import logging
import math
import threading
import time
import uuid
from collections.abc import AsyncIterator, Mapping, Sequence
from contextlib import asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any, Protocol, TypeVar

import httpx

logger = logging.getLogger(__name__)

T = TypeVar("T")

DEP_TTL_SECONDS = 7 * 24 * 3600


class CacheError(RuntimeError):
    """A sanitized cache failure."""


def utc_now_iso() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds")


def stable_key(prefix: str, namespace: str, *parts: object) -> str:
    """Build a deterministic key from JSON-serializable parts."""
    payload = json.dumps(parts, sort_keys=True, separators=(",", ":"), default=str)
    digest = hashlib.sha256(payload.encode("utf-8")).hexdigest()
    return f"{prefix}:{namespace}:{digest[:40]}"


def cosine_similarity(a: Sequence[float], b: Sequence[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b, strict=True))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a == 0 or norm_b == 0:
        return 0.0
    return dot / (norm_a * norm_b)


class CacheBackend(Protocol):
    name: str

    async def get(self, key: str) -> str | None: ...

    async def mget(self, keys: Sequence[str]) -> list[str | None]: ...

    async def set(self, key: str, value: str, ttl_seconds: int) -> None: ...

    async def set_nx(self, key: str, value: str, ttl_seconds: float) -> bool: ...

    async def delete(self, key: str) -> None: ...

    async def delete_many(self, keys: Sequence[str]) -> int: ...

    async def incr(self, key: str, ttl_seconds: int) -> int: ...

    async def sadd(self, key: str, member: str, ttl_seconds: int) -> None: ...

    async def srem(self, key: str, member: str) -> None: ...

    async def smembers(self, key: str) -> list[str]: ...

    async def scard(self, key: str) -> int: ...

    async def spop(self, key: str, count: int) -> list[str]: ...

    async def ping(self) -> bool: ...

    async def aclose(self) -> None: ...


@dataclass(slots=True)
class _MemoryValue:
    value: str
    expires_at: float


@dataclass(slots=True)
class _MemorySet:
    members: set[str]
    expires_at: float


class MemoryCache:
    """Process-local TTL cache used for tests and the offline fallback."""

    name = "memory"

    def __init__(self) -> None:
        self._values: dict[str, _MemoryValue] = {}
        self._sets: dict[str, _MemorySet] = {}
        self._lock = threading.RLock()

    def _purge(self) -> None:
        now = time.monotonic()
        for key in [k for k, v in self._values.items() if v.expires_at <= now]:
            self._values.pop(key, None)
        for key in [k for k, v in self._sets.items() if v.expires_at <= now]:
            self._sets.pop(key, None)

    async def get(self, key: str) -> str | None:
        with self._lock:
            entry = self._values.get(key)
            if entry is None or entry.expires_at <= time.monotonic():
                self._values.pop(key, None)
                return None
            return entry.value

    async def mget(self, keys: Sequence[str]) -> list[str | None]:
        return [await self.get(key) for key in keys]

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        with self._lock:
            self._values[key] = _MemoryValue(value, time.monotonic() + ttl_seconds)

    async def set_nx(self, key: str, value: str, ttl_seconds: float) -> bool:
        with self._lock:
            entry = self._values.get(key)
            if entry is not None and entry.expires_at > time.monotonic():
                return False
            self._values[key] = _MemoryValue(value, time.monotonic() + ttl_seconds)
            return True

    async def delete(self, key: str) -> None:
        with self._lock:
            self._values.pop(key, None)
            self._sets.pop(key, None)

    async def delete_many(self, keys: Sequence[str]) -> int:
        deleted = 0
        with self._lock:
            for key in dict.fromkeys(keys):
                if key in self._values:
                    deleted += 1
                self._values.pop(key, None)
                self._sets.pop(key, None)
        return deleted

    async def incr(self, key: str, ttl_seconds: int) -> int:
        with self._lock:
            entry = self._values.get(key)
            current = 0
            if entry is not None and entry.expires_at > time.monotonic():
                current = int(entry.value)
            value = current + 1
            self._values[key] = _MemoryValue(str(value), time.monotonic() + ttl_seconds)
            return value

    async def sadd(self, key: str, member: str, ttl_seconds: int) -> None:
        with self._lock:
            entry = self._sets.get(key)
            if entry is None or entry.expires_at <= time.monotonic():
                entry = _MemorySet(set(), time.monotonic() + ttl_seconds)
                self._sets[key] = entry
            entry.members.add(member)

    async def srem(self, key: str, member: str) -> None:
        with self._lock:
            entry = self._sets.get(key)
            if entry:
                entry.members.discard(member)

    async def smembers(self, key: str) -> list[str]:
        with self._lock:
            entry = self._sets.get(key)
            if entry is None or entry.expires_at <= time.monotonic():
                self._sets.pop(key, None)
                return []
            return sorted(entry.members)

    async def scard(self, key: str) -> int:
        return len(await self.smembers(key))

    async def spop(self, key: str, count: int) -> list[str]:
        with self._lock:
            entry = self._sets.get(key)
            if entry is None or entry.expires_at <= time.monotonic():
                self._sets.pop(key, None)
                return []
            popped = sorted(entry.members)[:count]
            for member in popped:
                entry.members.discard(member)
            return popped

    async def ping(self) -> bool:
        return True

    async def aclose(self) -> None:
        return None

    async def clear(self) -> None:
        with self._lock:
            self._values.clear()
            self._sets.clear()


class UpstashCache:
    """Upstash Redis REST client. Uses the documented command-array protocol."""

    name = "upstash"

    def __init__(
        self,
        rest_url: str,
        token: str,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_seconds: float = 5.0,
    ) -> None:
        self._url = rest_url.rstrip("/")
        self._token = token
        self._transport = transport
        self._timeout = timeout_seconds
        self._client: httpx.AsyncClient | None = None

    def _http(self) -> httpx.AsyncClient:
        """Reuse one client so keep-alive avoids a handshake per command."""
        if self._client is None or self._client.is_closed:
            self._client = httpx.AsyncClient(
                timeout=httpx.Timeout(self._timeout, connect=3.0),
                transport=self._transport,
            )
        return self._client

    async def aclose(self) -> None:
        client, self._client = self._client, None
        if client is not None and not client.is_closed:
            await client.aclose()

    async def _execute(self, command: Sequence[object]) -> Any:
        try:
            response = await self._http().post(
                self._url,
                json=list(command),
                headers={
                    "Authorization": f"Bearer {self._token}",
                    "Content-Type": "application/json",
                },
            )
        except httpx.HTTPError as exc:
            raise CacheError("The Upstash cache could not be reached.") from exc
        if response.status_code != 200:
            raise CacheError(f"The Upstash cache returned HTTP {response.status_code}.")
        try:
            payload = response.json()
        except ValueError as exc:
            raise CacheError("The Upstash cache returned a non-JSON response.") from exc
        if isinstance(payload, dict) and payload.get("error"):
            raise CacheError("The Upstash cache rejected the command.")
        return payload.get("result") if isinstance(payload, dict) else payload

    async def _pipeline(self, commands: Sequence[Sequence[object]]) -> list[Any]:
        try:
            response = await self._http().post(
                f"{self._url}/pipeline",
                json=[list(command) for command in commands],
                headers={
                    "Authorization": f"Bearer {self._token}",
                    "Content-Type": "application/json",
                },
            )
        except httpx.HTTPError as exc:
            raise CacheError("The Upstash cache could not be reached.") from exc
        if response.status_code != 200:
            raise CacheError(f"The Upstash cache returned HTTP {response.status_code}.")
        try:
            payload = response.json()
        except ValueError as exc:
            raise CacheError("The Upstash cache returned a non-JSON response.") from exc
        if not isinstance(payload, list):
            raise CacheError("The Upstash cache returned an unexpected pipeline payload.")
        results: list[Any] = []
        for item in payload:
            if isinstance(item, dict) and item.get("error"):
                raise CacheError("The Upstash cache rejected a pipeline command.")
            results.append(item.get("result") if isinstance(item, dict) else item)
        return results

    async def get(self, key: str) -> str | None:
        value = await self._execute(("GET", key))
        return value if isinstance(value, str) else None

    async def mget(self, keys: Sequence[str]) -> list[str | None]:
        if not keys:
            return []
        values = await self._execute(("MGET", *keys))
        if not isinstance(values, list):
            return [None] * len(keys)
        return [value if isinstance(value, str) else None for value in values]

    async def set(self, key: str, value: str, ttl_seconds: int) -> None:
        await self._execute(("SET", key, value, "EX", ttl_seconds))

    async def set_nx(self, key: str, value: str, ttl_seconds: float) -> bool:
        millis = max(1, int(ttl_seconds * 1000))
        result = await self._execute(("SET", key, value, "NX", "PX", millis))
        return isinstance(result, str) and result == "OK"

    async def delete(self, key: str) -> None:
        await self._execute(("DEL", key))

    async def delete_many(self, keys: Sequence[str]) -> int:
        unique = list(dict.fromkeys(keys))
        deleted = 0
        for start in range(0, len(unique), 500):
            chunk = unique[start : start + 500]
            result = await self._execute(("DEL", *chunk))
            if isinstance(result, int):
                deleted += result
        return deleted

    async def incr(self, key: str, ttl_seconds: int) -> int:
        results = await self._pipeline((("INCR", key), ("EXPIRE", key, ttl_seconds)))
        value = results[0] if results else 0
        return int(value) if isinstance(value, int) else 0

    async def sadd(self, key: str, member: str, ttl_seconds: int) -> None:
        await self._pipeline((("SADD", key, member), ("EXPIRE", key, ttl_seconds)))

    async def srem(self, key: str, member: str) -> None:
        await self._execute(("SREM", key, member))

    async def smembers(self, key: str) -> list[str]:
        values = await self._execute(("SMEMBERS", key))
        if not isinstance(values, list):
            return []
        return [value for value in values if isinstance(value, str)]

    async def scard(self, key: str) -> int:
        value = await self._execute(("SCARD", key))
        return int(value) if isinstance(value, int) else 0

    async def spop(self, key: str, count: int) -> list[str]:
        values = await self._execute(("SPOP", key, count))
        if isinstance(values, str):
            return [values]
        if not isinstance(values, list):
            return []
        return [value for value in values if isinstance(value, str)]

    async def ping(self) -> bool:
        result = await self._execute(("PING",))
        return isinstance(result, str) and result == "PONG"


@dataclass(slots=True)
class CacheStats:
    hits: dict[str, int] = field(default_factory=dict)
    misses: dict[str, int] = field(default_factory=dict)
    sets: int = 0
    errors: int = 0
    invalidations: int = 0
    invalidated_keys: int = 0
    stampede_waits: int = 0
    last_invalidation_ms: float | None = None
    last_invalidated_at: str | None = None
    last_error: str | None = None

    def hit(self, tier: str) -> None:
        self.hits[tier] = self.hits.get(tier, 0) + 1

    def miss(self, tier: str) -> None:
        self.misses[tier] = self.misses.get(tier, 0) + 1

    def as_dict(self) -> dict[str, Any]:
        tiers = sorted(set(self.hits) | set(self.misses))
        hit_rate = {}
        for tier in tiers:
            total = self.hits.get(tier, 0) + self.misses.get(tier, 0)
            hit_rate[tier] = round(self.hits.get(tier, 0) / total, 4) if total else 0.0
        total_hits = sum(self.hits.values())
        total_misses = sum(self.misses.values())
        return {
            "backend": None,
            "hits": dict(sorted(self.hits.items())),
            "misses": dict(sorted(self.misses.items())),
            "hitRate": hit_rate,
            "overallHitRate": round(total_hits / (total_hits + total_misses), 4)
            if (total_hits + total_misses)
            else 0.0,
            "sets": self.sets,
            "errors": self.errors,
            "invalidations": self.invalidations,
            "invalidatedKeys": self.invalidated_keys,
            "stampedeWaits": self.stampede_waits,
            "lastInvalidationMs": self.last_invalidation_ms,
            "lastInvalidatedAt": self.last_invalidated_at,
            "lastError": self.last_error,
        }


@dataclass(frozen=True, slots=True)
class InvalidationResult:
    dependencies: tuple[str, ...]
    keys_deleted: int
    latency_ms: float
    at: str


class CacheRegistry:
    """Chooses a backend and layers keys, statistics, and invalidation on top."""

    def __init__(
        self,
        *,
        prefix: str,
        backend: CacheBackend,
        lock_ttl_seconds: float = 30.0,
    ) -> None:
        self._prefix = prefix.rstrip(":")
        self._backend = backend
        self._lock_ttl = lock_ttl_seconds
        self._stats = CacheStats()
        self._stats_lock = threading.Lock()
        self._locks: dict[str, asyncio.Lock] = {}
        self._locks_guard = asyncio.Lock()

    @property
    def backend(self) -> CacheBackend:
        return self._backend

    @property
    def stats(self) -> CacheStats:
        return self._stats

    def key(self, namespace: str, *parts: object) -> str:
        return stable_key(self._prefix, namespace, *parts)

    def record_miss(self, tier: str) -> None:
        self._record(lambda: self._stats.miss(tier))

    def record_hit(self, tier: str) -> None:
        self._record(lambda: self._stats.hit(tier))

    def dependency_key(self, dependency: str) -> str:
        return f"{self._prefix}:dep:{dependency}"

    async def get_json(self, tier: str, key: str) -> dict[str, Any] | None:
        try:
            raw = await self._backend.get(key)
        except CacheError as exc:
            self._record_error(exc)
            return None
        if raw is None:
            self._record(lambda: self._stats.miss(tier))
            return None
        try:
            parsed = json.loads(raw)
        except json.JSONDecodeError:
            self._record(lambda: self._stats.miss(tier))
            return None
        if not isinstance(parsed, dict):
            self._record(lambda: self._stats.miss(tier))
            return None
        self._record(lambda: self._stats.hit(tier))
        return parsed

    async def set_json(
        self,
        key: str,
        value: Mapping[str, Any],
        *,
        ttl_seconds: int,
        dependencies: Sequence[str] = (),
    ) -> None:
        payload = json.dumps(value, sort_keys=True, default=str)
        try:
            await self._backend.set(key, payload, ttl_seconds)
            for dependency in dependencies:
                await self._backend.sadd(self.dependency_key(dependency), key, DEP_TTL_SECONDS)
        except CacheError as exc:
            self._record_error(exc)
            return
        self._record(lambda: setattr(self._stats, "sets", self._stats.sets + 1))

    async def delete(self, key: str) -> None:
        try:
            await self._backend.delete(key)
        except CacheError as exc:
            self._record_error(exc)

    async def incr(self, key: str, ttl_seconds: int) -> int:
        try:
            return await self._backend.incr(key, ttl_seconds)
        except CacheError as exc:
            self._record_error(exc)
            return 0

    async def invalidate(self, dependencies: Sequence[str]) -> InvalidationResult:
        started = time.perf_counter()
        deleted = 0
        for dependency in dict.fromkeys(dependencies):
            dep_key = self.dependency_key(dependency)
            try:
                members = await self._backend.smembers(dep_key)
                if members:
                    deleted += await self._backend.delete_many(members)
                await self._backend.delete(dep_key)
            except CacheError as exc:
                self._record_error(exc)
                continue
        latency_ms = round((time.perf_counter() - started) * 1000, 2)
        at = utc_now_iso()

        def _record() -> None:
            self._stats.invalidations += 1
            self._stats.invalidated_keys += deleted
            self._stats.last_invalidation_ms = latency_ms
            self._stats.last_invalidated_at = at

        self._record(_record)
        logger.info(
            "Invalidated cache dependencies=%s keys=%d latency_ms=%.2f",
            list(dependencies),
            deleted,
            latency_ms,
        )
        return InvalidationResult(
            dependencies=tuple(dependencies),
            keys_deleted=deleted,
            latency_ms=latency_ms,
            at=at,
        )

    @asynccontextmanager
    async def single_flight(self, key: str, *, wait_seconds: float = 20.0) -> AsyncIterator[bool]:
        """Serialize identical work. Yields True for the leader, False for a waiter.

        Only the leader computes and writes. Waiters never hold the local lock;
        they poll the cache in parallel and give up after ``wait_seconds``
        (enforced by the caller's ``wait_for_json``). If another process already
        owns the distributed lock, this process becomes a waiter too, so a
        cross-process stampede still resolves to one compute.
        """
        async with self._locks_guard:
            if len(self._locks) > 2048:
                self._locks.clear()
            local = self._locks.setdefault(key, asyncio.Lock())

        if local.locked():
            self._record(
                lambda: setattr(self._stats, "stampede_waits", self._stats.stampede_waits + 1)
            )
            yield False
            return

        await local.acquire()
        lock_key = f"{key}:lock"
        token = uuid.uuid4().hex
        leader = False
        try:
            try:
                leader = await self._backend.set_nx(lock_key, token, self._lock_ttl)
            except CacheError as exc:
                # Failing open is safer than failing the request; the caller
                # still re-checks the cache before recomputing.
                self._record_error(exc)
                leader = True
            if not leader:
                self._record(
                    lambda: setattr(self._stats, "stampede_waits", self._stats.stampede_waits + 1)
                )
            yield leader
        finally:
            if leader:
                try:
                    await self._backend.delete(lock_key)
                except CacheError as exc:
                    self._record_error(exc)
            local.release()
            async with self._locks_guard:
                if not local.locked() and self._locks.get(key) is local:
                    self._locks.pop(key, None)

    async def wait_for_json(
        self,
        tier: str,
        key: str,
        *,
        timeout_seconds: float,
        interval_seconds: float = 0.05,
    ) -> dict[str, Any] | None:
        deadline = time.monotonic() + timeout_seconds
        while time.monotonic() < deadline:
            await asyncio.sleep(interval_seconds)
            cached = await self.get_json(tier, key)
            if cached is not None:
                return cached
        return None

    async def dependency_count(self, dependency: str) -> int:
        try:
            return await self._backend.scard(self.dependency_key(dependency))
        except CacheError as exc:
            self._record_error(exc)
            return 0

    async def health(self) -> bool:
        try:
            return await self._backend.ping()
        except CacheError as exc:
            self._record_error(exc)
            return False

    async def aclose(self) -> None:
        await self._backend.aclose()

    def snapshot(self) -> dict[str, Any]:
        with self._stats_lock:
            data = self._stats.as_dict()
        data["backend"] = self._backend.name
        data["prefix"] = self._prefix
        return data

    def _record(self, action: Any) -> None:
        with self._stats_lock:
            action()

    def _record_error(self, exc: Exception) -> None:
        def _apply() -> None:
            self._stats.errors += 1
            self._stats.last_error = str(exc)[:300]

        self._record(_apply)


class SemanticCache:
    """Bounded similarity cache over a versioned set of cached queries.

    It is deliberately not a vector index: Upstash does not provide ANN search.
    The candidate set is capped, fetched in one ``MGET``, and scored in Python.
    """

    def __init__(
        self,
        registry: CacheRegistry,
        *,
        namespace: str,
        threshold: float,
        max_entries: int,
    ) -> None:
        self._registry = registry
        self._namespace = namespace
        self._threshold = threshold
        self._max_entries = max_entries

    def _index_key(self, version: str) -> str:
        return self._registry.key("semidx", self._namespace, version)

    def _entry_key(self, version: str, digest: str) -> str:
        return self._registry.key("sem", self._namespace, version, digest)

    async def lookup(self, version: str, embedding: Sequence[float]) -> dict[str, Any] | None:
        index = self._index_key(version)
        try:
            members = await self._registry.backend.smembers(index)
            if not members:
                self._registry.stats.miss("semantic")
                return None
            keys = [self._entry_key(version, member) for member in members]
            raw_values = await self._registry.backend.mget(keys)
        except CacheError as exc:
            self._registry._record_error(exc)
            self._registry.stats.miss("semantic")
            return None

        best: tuple[float, dict[str, Any]] | None = None
        for raw in raw_values:
            if raw is None:
                continue
            try:
                entry = json.loads(raw)
            except json.JSONDecodeError:
                continue
            if not isinstance(entry, dict):
                continue
            query_embedding = entry.get("embedding")
            payload = entry.get("payload")
            if not isinstance(query_embedding, list) or not isinstance(payload, dict):
                continue
            score = cosine_similarity([float(x) for x in query_embedding], embedding)
            if best is None or score > best[0]:
                best = (score, payload)
        if best is not None and best[0] >= self._threshold:
            self._record_lookup(True)
            result = dict(best[1])
            result["_similarity"] = round(best[0], 4)
            return result
        self._record_lookup(False)
        return None

    async def store(
        self,
        version: str,
        *,
        query: str,
        embedding: Sequence[float],
        payload: Mapping[str, Any],
        dependencies: Sequence[str],
        ttl_seconds: int,
    ) -> None:
        digest = hashlib.sha256(query.encode("utf-8")).hexdigest()[:32]
        key = self._entry_key(version, digest)
        index = self._index_key(version)
        value = {
            "query": query[:400],
            "embedding": [round(float(x), 6) for x in embedding],
            "payload": dict(payload),
        }
        try:
            await self._registry.backend.set(key, json.dumps(value, sort_keys=True), ttl_seconds)
            await self._registry.backend.sadd(index, digest, ttl_seconds)
            for dependency in dependencies:
                await self._registry.backend.sadd(
                    self._registry.dependency_key(dependency), key, DEP_TTL_SECONDS
                )
            count = await self._registry.backend.scard(index)
            if count > self._max_entries:
                overflow = await self._registry.backend.spop(index, count - self._max_entries)
                for member in overflow:
                    await self._registry.backend.delete(self._entry_key(version, member))
        except CacheError as exc:
            self._registry._record_error(exc)
            return
        self._registry._record(
            lambda: setattr(self._registry.stats, "sets", self._registry.stats.sets + 1)
        )

    def _record_lookup(self, hit: bool) -> None:
        if hit:
            self._registry._record(lambda: self._registry.stats.hit("semantic"))
        else:
            self._registry._record(lambda: self._registry.stats.miss("semantic"))


def build_cache_registry(
    *,
    prefix: str,
    backend: str,
    upstash_url: str | None,
    upstash_token: str | None,
    lock_ttl_seconds: float = 30.0,
    transport: httpx.AsyncBaseTransport | None = None,
) -> CacheRegistry:
    chosen: CacheBackend
    if backend == "upstash" or (backend == "auto" and upstash_url and upstash_token):
        if not (upstash_url and upstash_token):
            raise CacheError("Upstash is selected but its REST credentials are missing.")
        chosen = UpstashCache(upstash_url, upstash_token, transport=transport)
    else:
        chosen = MemoryCache()
    return CacheRegistry(prefix=prefix, backend=chosen, lock_ttl_seconds=lock_ttl_seconds)


__all__ = [
    "CacheBackend",
    "CacheError",
    "CacheRegistry",
    "CacheStats",
    "InvalidationResult",
    "MemoryCache",
    "SemanticCache",
    "UpstashCache",
    "build_cache_registry",
    "cosine_similarity",
    "stable_key",
    "utc_now_iso",
]
