"""Measure the cache and gateway control plane against a real REST backend.

This benchmarks cache mechanics only: hit rates over a fixed workload, semantic
similarity separation, stampede suppression, and invalidation latency. It does
not measure model quality or answer correctness.

It refuses to run without an explicit REST URL and token so a result can never
be silently attributed to the in-memory fallback. Prices are never assumed:
cost fields stay null unless rates are supplied.

Reproduce (local Upstash-compatible REST shim):

    redis:7-alpine on 127.0.0.1:56379
    hiett/serverless-redis-http on 127.0.0.1:58079 (SRH_TOKEN=local-dev-token)

    $env:CACHE_BENCH_URL = "http://127.0.0.1:58079"
    $env:CACHE_BENCH_TOKEN = "local-dev-token"
    uv run python evals/cache_bench.py
"""

from __future__ import annotations

import asyncio
import json
import os
import platform
import statistics
import time
from collections.abc import Sequence
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from portfolio_ai.gateway.answer_cache import AnswerCache
from portfolio_ai.gateway.cache import CacheRegistry, UpstashCache, cosine_similarity
from portfolio_ai.gateway.usage import UsageLedger
from portfolio_ai.gateway.versions import KnowledgeVersionTracker
from portfolio_ai.rag.embeddings import build_embedding_provider

BASE_QUESTIONS = [
    "Which repository is about a SQL retrieval-augmented chatbot?",
    "Which repository implements super resolution with a GAN?",
    "Which repository is an agentic MLOps pipeline for breast cancer prediction?",
    "Which repository uses an SVM for breast cancer prediction?",
    "Which repository is the OpenMCP tool integration platform?",
    "Which repository builds an emotional intelligence chatbot?",
]

# Deliberate near-duplicates: a semantic cache should serve these from the
# stored answer at the configured threshold. Reported per-question, not assumed.
PARAPHRASES = [
    "Which repo covers a SQL RAG chatbot?",
    "Which project does super resolution using a generative adversarial network?",
    "Which repo contains an agentic MLOps pipeline for breast cancer?",
    "Which project predicts breast cancer with an SVM?",
    "Which repository is the OpenMCP tool integration platform?",
    "Which repo is an emotional intelligence chatbot?",
]

# Unrelated questions must not hit the semantic cache (false-positive probe).
UNRELATED = [
    "What is the capital of Portugal?",
    "How do I bake sourdough bread?",
    "What year did the Berlin Wall fall?",
    "Recommend a good hiking trail in Norway.",
    "How does photosynthesis work in plants?",
    "What is the boiling point of mercury?",
]

PREFIX = "bench"
TTL = 900


def _percentile(values: Sequence[float], fraction: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    index = min(len(ordered) - 1, max(0, round(fraction * (len(ordered) - 1))))
    return ordered[index]


def _latency_summary(values: Sequence[float]) -> dict[str, float | int]:
    return {
        "samples": len(values),
        "meanMs": round(statistics.fmean(values), 3) if values else 0.0,
        "p50Ms": round(_percentile(values, 0.50), 3),
        "p95Ms": round(_percentile(values, 0.95), 3),
        "maxMs": round(max(values), 3) if values else 0.0,
    }


async def _latency_round_trips(registry: CacheRegistry) -> dict[str, Any]:
    set_samples: list[float] = []
    get_samples: list[float] = []
    for index in range(100):
        key = registry.key("bench", "latency", index)
        started = time.perf_counter()
        await registry.set_json(key, {"i": index}, ttl_seconds=TTL)
        set_samples.append((time.perf_counter() - started) * 1000)
        started = time.perf_counter()
        payload = await registry.get_json("latency", key)
        get_samples.append((time.perf_counter() - started) * 1000)
        if payload != {"i": index}:
            raise RuntimeError("Cache round trip returned the wrong payload.")
    return {
        "set": _latency_summary(set_samples),
        "get": _latency_summary(get_samples),
    }


async def _exact_workload(cache: AnswerCache) -> dict[str, Any]:
    version = "bench-v1"
    latencies: list[float] = []
    hits = 0
    misses = 0
    total = 0
    for question in BASE_QUESTIONS:
        key = cache.exact_key(
            version=version,
            question=question,
            filters="bench",
            history="none",
            limit=5,
            task="answer",
            prompt_version="v1",
        )
        await cache.store(
            version=version,
            question=question,
            exact_key=key,
            embedding=[],
            payload={"text": f"answer for {question}"},
            dependencies=("github",),
            exact_ttl_seconds=TTL,
            semantic_ttl_seconds=TTL,
            semantic_enabled=False,
        )
        for _repeat in range(5):
            started = time.perf_counter()
            payload = await cache.get_exact(key, version=version)
            latencies.append((time.perf_counter() - started) * 1000)
            total += 1
            if payload is None:
                misses += 1
            else:
                hits += 1
    return {
        "requests": total,
        "hits": hits,
        "misses": misses,
        "hitRate": round(hits / total, 4) if total else 0.0,
        "lookup": _latency_summary(latencies),
    }


async def _semantic_workload(cache: AnswerCache, embeddings: Any) -> dict[str, Any]:
    version = "bench-sem-v1"
    vectors = [_vector(embeddings, question) for question in BASE_QUESTIONS]
    for question, vector in zip(BASE_QUESTIONS, vectors, strict=True):
        key = cache.exact_key(
            version=version,
            question=question,
            filters="bench",
            history="none",
            limit=5,
            task="answer",
            prompt_version="v1",
        )
        await cache.store(
            version=version,
            question=question,
            exact_key=key,
            embedding=vector,
            payload={"text": f"answer for {question}", "answerId": question[:16]},
            dependencies=("github",),
            exact_ttl_seconds=TTL,
            semantic_ttl_seconds=TTL,
            semantic_enabled=True,
        )

    paraphrase_hits = 0
    paraphrase_rows: list[dict[str, Any]] = []
    paraphrase_similarities: list[float] = []
    for original, paraphrase in zip(BASE_QUESTIONS, PARAPHRASES, strict=True):
        query_vector = _vector(embeddings, paraphrase)
        payload = await cache.get_semantic(version=version, embedding=query_vector)
        best = max(cosine_similarity(vector, query_vector) for vector in vectors)
        paraphrase_similarities.append(best)
        hit = payload is not None
        paraphrase_hits += int(hit)
        paraphrase_rows.append(
            {
                "original": original,
                "paraphrase": paraphrase,
                "bestSimilarity": round(best, 4),
                "servedAnswerFor": payload.get("answerId") if payload else None,
                "hit": hit,
            }
        )

    unrelated_hits = 0
    unrelated_rows: list[dict[str, Any]] = []
    unrelated_similarities: list[float] = []
    for question in UNRELATED:
        query_vector = _vector(embeddings, question)
        payload = await cache.get_semantic(version=version, embedding=query_vector)
        best = max(cosine_similarity(vector, query_vector) for vector in vectors)
        unrelated_similarities.append(best)
        unrelated_hits += int(payload is not None)
        unrelated_rows.append(
            {
                "question": question,
                "bestSimilarity": round(best, 4),
                "servedAnswerFor": payload.get("answerId") if payload else None,
                "hit": payload is not None,
            }
        )

    sweep = []
    for threshold in (0.80, 0.85, 0.90, 0.93, 0.95, 0.97):
        paraphrases_at = sum(1 for value in paraphrase_similarities if value >= threshold)
        unrelated_at = sum(1 for value in unrelated_similarities if value >= threshold)
        sweep.append(
            {
                "threshold": threshold,
                "paraphraseHits": paraphrases_at,
                "paraphraseHitRate": round(paraphrases_at / len(PARAPHRASES), 4),
                "unrelatedFalsePositives": unrelated_at,
            }
        )

    return {
        "stored": len(BASE_QUESTIONS),
        "paraphraseQueries": len(PARAPHRASES),
        "paraphraseHits": paraphrase_hits,
        "paraphraseHitRate": round(paraphrase_hits / len(PARAPHRASES), 4),
        "paraphrases": paraphrase_rows,
        "unrelatedQueries": len(UNRELATED),
        "unrelatedHits": unrelated_hits,
        "unrelated": unrelated_rows,
        "thresholdSweep": sweep,
    }


async def _retrieval_workload(
    registry: CacheRegistry, versions: KnowledgeVersionTracker
) -> dict[str, Any]:
    version = await versions.current_async()
    keys = [registry.key("retrieval", version, f"q-{index}") for index in range(20)]
    for key in keys:
        await registry.set_json(key, {"ok": True}, ttl_seconds=TTL, dependencies=("github",))
    hits = 0
    for index in range(100):
        payload = await registry.get_json("retrieval", keys[index % len(keys)])
        hits += int(payload is not None)
    return {
        "uniqueKeys": len(keys),
        "requests": 100,
        "hits": hits,
        "hitRate": round(hits / 100, 4),
    }


async def _stampede(registry: CacheRegistry) -> dict[str, Any]:
    key = registry.key("bench", "stampede")
    leaders = 0
    completions = 0
    started = time.perf_counter()

    async def worker() -> None:
        nonlocal leaders, completions
        async with registry.single_flight(key, wait_seconds=10.0) as leader:
            if leader:
                leaders += 1
                await asyncio.sleep(0.05)
                await registry.set_json(key, {"value": "computed"}, ttl_seconds=TTL)
            else:
                await registry.wait_for_json("stampede", key, timeout_seconds=10.0)
            value = await registry.get_json("stampede", key)
            if value == {"value": "computed"}:
                completions += 1

    await asyncio.gather(*(worker() for _ in range(40)))
    elapsed_ms = round((time.perf_counter() - started) * 1000, 2)
    return {
        "concurrentRequests": 40,
        "leaders": leaders,
        "completedWithValue": completions,
        "elapsedMs": elapsed_ms,
        "stampedeWaits": registry.snapshot()["stampedeWaits"],
    }


async def _invalidation(registry: CacheRegistry) -> dict[str, Any]:
    tracker = KnowledgeVersionTracker(repository=None, registry=registry)
    trials: list[dict[str, Any]] = []
    for trial in range(3):
        before_version = await tracker.current_async()
        for index in range(60):
            await registry.set_json(
                registry.key("bench", "inv", trial, "github", index),
                {"v": before_version},
                ttl_seconds=TTL,
                dependencies=("github",),
            )
            await registry.set_json(
                registry.key("bench", "inv", trial, "resume", index),
                {"v": before_version},
                ttl_seconds=TTL,
                dependencies=("resume",),
            )
        started = time.perf_counter()
        result = await tracker.bump(("github",))
        elapsed_ms = round((time.perf_counter() - started) * 1000, 3)
        after_version = await tracker.current_async()
        stale = 0
        for index in range(60):
            payload = await registry.get_json(
                "answer-exact", registry.key("bench", "inv", trial, "github", index)
            )
            stale += int(payload is not None)
        resume_survived = await registry.get_json(
            "answer-exact", registry.key("bench", "inv", trial, "resume", 0)
        )
        trials.append(
            {
                "keysSeededPerDependency": 60,
                "keysDeleted": result.keys_deleted if result else 0,
                "invalidationLatencyMs": elapsed_ms,
                "versionChanged": before_version != after_version,
                "staleReads": stale,
                "unrelatedDependencySurvived": resume_survived is not None,
            }
        )
    latencies = [float(trial["invalidationLatencyMs"]) for trial in trials]
    return {
        "trials": trials,
        "invalidationLatency": _latency_summary(latencies),
    }


async def _usage_simulation(cache: AnswerCache) -> dict[str, Any]:
    """Model a request stream where the exact cache serves most repeats."""
    ledger = UsageLedger(daily_token_budget=0)
    version = "bench-usage-v1"
    prompt_tokens = 900
    completion_tokens = 160
    requests = 60
    cache_hits = 0
    for index in range(requests):
        question = BASE_QUESTIONS[index % len(BASE_QUESTIONS)]
        key = cache.exact_key(
            version=version,
            question=question,
            filters="bench",
            history="none",
            limit=5,
            task="answer",
            prompt_version="v1",
        )
        payload = await cache.get_exact(key, version=version)
        if payload is None:
            ledger.record_call(
                model="bench-model",
                task="answer",
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            )
            await cache.store(
                version=version,
                question=question,
                exact_key=key,
                embedding=[],
                payload={"text": "answer"},
                dependencies=("github",),
                exact_ttl_seconds=TTL,
                semantic_ttl_seconds=TTL,
                semantic_enabled=False,
            )
        else:
            cache_hits += 1
            ledger.record_cache_hit(
                tier="answer-exact",
                prompt_tokens=prompt_tokens,
                completion_tokens=completion_tokens,
            )
    snapshot = ledger.snapshot()
    calls_avoided = cache_hits
    prompt_avoided = int(snapshot["avoidedPromptTokens"])
    completion_avoided = int(snapshot["avoidedCompletionTokens"])
    return {
        "requests": requests,
        "cacheHits": cache_hits,
        "hitRate": round(cache_hits / requests, 4),
        "generationCalls": int(snapshot["calls"]),
        "callsAvoided": calls_avoided,
        "tokensAvoided": prompt_avoided + completion_avoided,
        "estimatedCostUsd": snapshot["estimatedCostUsd"],
        "priceConfigured": snapshot["priceConfigured"],
        "assumptions": {
            "promptTokensPerAnswer": prompt_tokens,
            "completionTokensPerAnswer": completion_tokens,
            "note": "Synthetic prompt budget for accounting only; not a measured LLM call.",
        },
    }


def _vector(embeddings: Any, text: str) -> list[float]:
    return [float(value) for value in embeddings.embed_query(text)]


async def _run() -> dict[str, Any]:
    url = os.environ.get("CACHE_BENCH_URL")
    token = os.environ.get("CACHE_BENCH_TOKEN")
    if not url or not token:
        raise SystemExit(
            "Set CACHE_BENCH_URL and CACHE_BENCH_TOKEN. "
            "Refusing to benchmark the in-memory fallback as if it were Upstash."
        )
    started_at = datetime.now(UTC).isoformat(timespec="seconds")
    backend = UpstashCache(url, token)
    registry = CacheRegistry(prefix=PREFIX, backend=backend, lock_ttl_seconds=10.0)
    if not await registry.health():
        raise SystemExit("The cache backend did not answer PING.")

    embeddings = build_embedding_provider(
        provider="fastembed",
        model="BAAI/bge-small-en-v1.5",
        dimensions=384,
        cache_dir=None,
    )
    answers = AnswerCache(registry, threshold=0.93, max_entries=200)
    versions = KnowledgeVersionTracker(repository=None, registry=registry)

    results: dict[str, Any] = {
        "measuredAt": started_at,
        "environment": {
            "platform": platform.platform(),
            "python": platform.python_version(),
            "cacheEndpoint": url,
            "backendName": backend.name,
            "note": "Local Docker redis:7-alpine behind hiett/serverless-redis-http, "
            "not a live Upstash account.",
        },
        "settings": {
            "prefix": PREFIX,
            "exactTtlSeconds": TTL,
            "semanticThreshold": 0.93,
            "semanticMaxEntries": 200,
            "embeddingModel": "BAAI/bge-small-en-v1.5",
        },
        "roundTripLatency": await _latency_round_trips(registry),
        "exactCache": await _exact_workload(answers),
        "semanticCache": await _semantic_workload(answers, embeddings),
        "retrievalCache": await _retrieval_workload(registry, versions),
        "stampede": await _stampede(registry),
        "invalidation": await _invalidation(registry),
        "usageSimulation": await _usage_simulation(answers),
    }
    results["cacheStats"] = registry.snapshot()
    await registry.aclose()
    return results


def main() -> None:
    results = asyncio.run(_run())
    out_dir = Path(__file__).resolve().parent
    stamp = results["measuredAt"].replace(":", "").replace("-", "")
    out_path = out_dir / f"cache_bench_{stamp}.json"
    out_path.write_text(json.dumps(results, indent=2) + "\n", encoding="utf-8")

    exact = results["exactCache"]
    semantic = results["semanticCache"]
    invalidation = results["invalidation"]
    usage = results["usageSimulation"]
    print(f"wrote {out_path}")
    print(f"exact hit rate: {exact['hitRate']} ({exact['hits']}/{exact['requests']})")
    print(
        "semantic paraphrase hit rate: "
        f"{semantic['paraphraseHitRate']} "
        f"({semantic['paraphraseHits']}/{semantic['paraphraseQueries']})"
    )
    print(
        "semantic unrelated false positives: "
        f"{semantic['unrelatedHits']}/{semantic['unrelatedQueries']}"
    )
    print(f"invalidation p50: {invalidation['invalidationLatency']['p50Ms']} ms")
    print(
        f"stampede: {results['stampede']['leaders']} leader(s) for "
        f"{results['stampede']['concurrentRequests']} concurrent requests"
    )
    print(
        f"usage sim: {usage['callsAvoided']} calls / {usage['tokensAvoided']} tokens avoided; "
        f"cost={usage['estimatedCostUsd']}"
    )


if __name__ == "__main__":
    main()
