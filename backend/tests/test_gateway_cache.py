"""Cache behavior: TTL, dependency invalidation, semantic lookup, and Upstash."""

from __future__ import annotations

import asyncio
import json

import httpx
import pytest

from portfolio_ai.gateway.answer_cache import AnswerCache
from portfolio_ai.gateway.cache import (
    CacheError,
    CacheRegistry,
    MemoryCache,
    SemanticCache,
    UpstashCache,
    build_cache_registry,
    cosine_similarity,
    stable_key,
)


def _registry() -> CacheRegistry:
    return CacheRegistry(prefix="test:v1", backend=MemoryCache(), lock_ttl_seconds=2.0)


async def test_stable_key_is_deterministic_and_order_independent() -> None:
    first = stable_key("p", "ns", {"b": 2, "a": 1})
    second = stable_key("p", "ns", {"a": 1, "b": 2})
    assert first == second
    assert first != stable_key("p", "ns", {"a": 2, "b": 1})


async def test_set_and_get_json_roundtrip() -> None:
    registry = _registry()
    key = registry.key("answer", "q")
    await registry.set_json(key, {"text": "hello"}, ttl_seconds=30)
    assert await registry.get_json("answer-exact", key) == {"text": "hello"}
    assert registry.snapshot()["hits"]["answer-exact"] == 1


async def test_dependency_invalidation_deletes_keys_and_measures_latency() -> None:
    registry = _registry()
    key = registry.key("answer", "q")
    await registry.set_json(key, {"text": "hello"}, ttl_seconds=30, dependencies=("resume",))
    result = await registry.invalidate(("resume",))
    assert result.keys_deleted == 1
    assert result.latency_ms >= 0
    assert await registry.get_json("answer-exact", key) is None
    snapshot = registry.snapshot()
    assert snapshot["invalidations"] == 1
    assert snapshot["invalidatedKeys"] == 1


async def test_single_flight_serializes_same_key_across_registries() -> None:
    backend = MemoryCache()
    first = CacheRegistry(prefix="test:v1", backend=backend, lock_ttl_seconds=2.0)
    second = CacheRegistry(prefix="test:v1", backend=backend, lock_ttl_seconds=2.0)
    events: list[str] = []

    async def worker(name: str, registry: CacheRegistry) -> None:
        async with registry.single_flight("lock-key") as leader:
            events.append(f"{name}:{'leader' if leader else 'waiter'}")
            await asyncio.sleep(0.02)

    await asyncio.gather(worker("a", first), worker("b", second))
    assert events.count("a:leader") + events.count("b:leader") == 1
    assert any(event.endswith(":waiter") for event in events)


async def test_waiters_never_become_leaders_after_the_leader_releases() -> None:
    registry = _registry()
    order: list[str] = []

    async def leader_task() -> None:
        async with registry.single_flight("lock-key") as leader:
            order.append(f"leader:{leader}")
            await asyncio.sleep(0.05)

    async def waiter_task(name: str) -> None:
        async with registry.single_flight("lock-key") as leader:
            order.append(f"{name}:{leader}")

    leader = asyncio.create_task(leader_task())
    await asyncio.sleep(0.01)
    await asyncio.gather(*(waiter_task(f"w{index}") for index in range(5)))
    await leader

    assert order.count("leader:True") == 1
    assert sum(1 for entry in order if entry.endswith(":False")) == 5
    assert registry.snapshot()["stampedeWaits"] == 5


async def test_semantic_cache_reuses_nearby_vectors() -> None:
    registry = _registry()
    semantic = SemanticCache(registry, namespace="sem", threshold=0.9, max_entries=10)
    await semantic.store(
        "v1",
        query="how does the rag pipeline work",
        embedding=[1.0, 0.0, 0.0],
        payload={"text": "answer"},
        dependencies=("github",),
        ttl_seconds=60,
    )
    hit = await semantic.lookup("v1", [0.99, 0.01, 0.0])
    assert hit is not None
    assert hit["text"] == "answer"
    miss = await semantic.lookup("v1", [0.0, 1.0, 0.0])
    assert miss is None
    assert cosine_similarity([1.0, 0.0], [1.0, 0.0]) == 1.0


async def test_answer_cache_rejects_old_versions_even_on_an_exact_key_hit() -> None:
    registry = _registry()
    cache = AnswerCache(registry, threshold=0.9, max_entries=10)
    key = cache.exact_key(
        version="v2",
        question="What is the RAG pipeline?",
        filters="f",
        history="h",
        limit=5,
        task="answer",
        prompt_version="v1",
    )
    # Simulate a stale write that survived invalidation: the payload still says v1.
    await registry.set_json(key, {"version": "v1", "text": "stale"}, ttl_seconds=60)
    assert await cache.get_exact(key, version="v2") is None


async def test_answer_cache_accepts_matching_version() -> None:
    registry = _registry()
    cache = AnswerCache(registry, threshold=0.9, max_entries=10)
    key = cache.exact_key(
        version="v2",
        question="What is the RAG pipeline?",
        filters="f",
        history="h",
        limit=5,
        task="answer",
        prompt_version="v1",
    )
    await cache.store(
        version="v2",
        question="What is the RAG pipeline?",
        exact_key=key,
        embedding=[],
        payload={"text": "fresh"},
        dependencies=(),
        exact_ttl_seconds=60,
        semantic_ttl_seconds=60,
        semantic_enabled=False,
    )
    hit = await cache.get_exact(key, version="v2")
    assert hit is not None
    assert hit["text"] == "fresh"
    assert hit["version"] == "v2"


async def test_memory_cache_respects_ttl(monkeypatch: pytest.MonkeyPatch) -> None:
    registry = _registry()
    key = registry.key("answer", "ttl")
    await registry.set_json(key, {"text": "x"}, ttl_seconds=1)
    import portfolio_ai.gateway.cache as cache_module

    now = cache_module.time.monotonic()
    monkeypatch.setattr(cache_module.time, "monotonic", lambda: now + 2)
    assert await registry.get_json("answer-exact", key) is None


async def test_upstash_client_uses_the_rest_protocol() -> None:
    calls: list[tuple[str, str]] = []
    batches: list[list[str]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        calls.append((request.url.path, request.headers.get("authorization", "")))
        command = json.loads(request.content)
        if request.url.path.endswith("/pipeline"):
            return httpx.Response(
                200,
                json=[{"result": item[0] == "INCR" and 1} for item in command],
            )
        if command[0] == "DEL":
            batches.append([str(item) for item in command[1:]])
            return httpx.Response(200, json={"result": len(command) - 1})
        if command[0] == "GET":
            return httpx.Response(200, json={"result": None})
        if command[0] == "SET":
            return httpx.Response(200, json={"result": "OK"})
        if command[0] == "PING":
            return httpx.Response(200, json={"result": "PONG"})
        return httpx.Response(200, json={"result": None})

    client = UpstashCache(
        "https://cache.test",
        "rest-token",
        transport=httpx.MockTransport(handler),
    )
    assert await client.get("a") is None
    await client.set("a", "b", 10)
    assert await client.set_nx("lock", "1", 1.0) is True
    assert await client.ping() is True
    assert await client.incr("counter", 60) == 1
    assert await client.delete_many(["k1", "k2", "k1"]) == 2
    assert batches == [["k1", "k2"]]
    assert all(auth == "Bearer rest-token" for _, auth in calls)
    await client.aclose()


async def test_upstash_errors_do_not_include_the_token() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(500, text="rest-token leaked?")

    client = UpstashCache(
        "https://cache.test",
        "rest-token",
        transport=httpx.MockTransport(handler),
    )
    with pytest.raises(CacheError) as exc_info:
        await client.get("a")
    assert "rest-token" not in str(exc_info.value)


def test_build_cache_registry_falls_back_to_memory_without_credentials() -> None:
    registry = build_cache_registry(
        prefix="p",
        backend="auto",
        upstash_url=None,
        upstash_token=None,
    )
    assert registry.backend.name == "memory"


def test_build_cache_registry_requires_credentials_when_selected() -> None:
    with pytest.raises(CacheError):
        build_cache_registry(
            prefix="p",
            backend="upstash",
            upstash_url=None,
            upstash_token=None,
        )
