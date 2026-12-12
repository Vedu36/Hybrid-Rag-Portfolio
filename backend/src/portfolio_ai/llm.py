"""LLM gateway for Ollama and OpenAI-compatible streaming APIs.

The gateway adds four policies on top of the raw provider calls:

* complexity routing between a fast and a strong Groq model;
* exact completion caching with a versioned, dependency-aware cache key;
* bounded retries with jittered exponential backoff and a per-model breaker;
* token budgets and usage accounting.

Provider failures are always sanitized. Credentials never enter a cache key,
log line, or exception message.
"""

from __future__ import annotations

import json
import time
from collections.abc import AsyncIterator, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import httpx

from portfolio_ai.config import Settings
from portfolio_ai.gateway.cache import CacheRegistry
from portfolio_ai.gateway.resilience import (
    CircuitBreakerRegistry,
    RetryPolicy,
    retry_async,
)
from portfolio_ai.gateway.routing import (
    ComplexityAssessment,
    ModelRoute,
    ModelRouter,
    classify_complexity,
)
from portfolio_ai.gateway.usage import (
    TokenBudgetExceededError,
    UsageLedger,
    estimate_messages_tokens,
    estimate_tokens,
)
from portfolio_ai.observability import record_event
from portfolio_ai.schemas import ProbeResult

_RETRY_STATUSES = frozenset({408, 409, 425, 429, 500, 502, 503, 504})


class ProviderError(RuntimeError):
    """A sanitized, user-facing provider failure."""


class ProviderHTTPError(ProviderError):
    """A provider responded with a non-200 status."""

    def __init__(self, message: str, *, status_code: int, retryable: bool) -> None:
        super().__init__(message)
        self.status_code = status_code
        self.retryable = retryable


class ProviderTransportError(ProviderError):
    """The provider could not be reached or timed out."""


@dataclass(frozen=True, slots=True)
class CompletionResult:
    text: str
    model: str
    task: str
    complexity: str
    cache_tier: str | None
    prompt_tokens: int
    completion_tokens: int
    latency_ms: int
    attempts: int
    fallback_used: bool
    route_reason: str

    def as_meta(self) -> dict[str, object]:
        return {
            "model": self.model,
            "task": self.task,
            "complexity": self.complexity,
            "cacheTier": self.cache_tier,
            "promptTokens": self.prompt_tokens,
            "completionTokens": self.completion_tokens,
            "latencyMs": self.latency_ms,
            "attempts": self.attempts,
            "fallbackUsed": self.fallback_used,
            "routeReason": self.route_reason,
        }


class LlmGateway:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        cache: CacheRegistry | None = None,
        usage: UsageLedger | None = None,
        router: ModelRouter | None = None,
        breakers: CircuitBreakerRegistry | None = None,
    ) -> None:
        self._settings = settings
        self._transport = transport
        self._cache = cache
        self._usage = usage
        self._router = router
        self._breakers = breakers
        self._retry = RetryPolicy(
            attempts=settings.gateway_max_retries,
            base_delay_seconds=settings.gateway_backoff_base_seconds,
            max_delay_seconds=settings.gateway_backoff_max_seconds,
        )

    # --- public API --------------------------------------------------------
    async def complete(
        self,
        messages: Sequence[Mapping[str, str]],
        *,
        task: str = "answer",
        question: str | None = None,
        history: Sequence[tuple[str, str]] = (),
        max_tokens: int | None = None,
        json_mode: bool = False,
        use_cache: bool = True,
        dependencies: Sequence[str] = (),
    ) -> str:
        """Collect a full response. Used when citations must be verified first."""
        result = await self.complete_with_meta(
            messages,
            task=task,
            question=question,
            history=history,
            max_tokens=max_tokens,
            json_mode=json_mode,
            use_cache=use_cache,
            dependencies=dependencies,
        )
        return result.text

    async def complete_with_meta(
        self,
        messages: Sequence[Mapping[str, str]],
        *,
        task: str = "answer",
        question: str | None = None,
        history: Sequence[tuple[str, str]] = (),
        max_tokens: int | None = None,
        json_mode: bool = False,
        use_cache: bool = True,
        dependencies: Sequence[str] = (),
    ) -> CompletionResult:
        normalized = [
            {
                "role": str(message.get("role", "user")),
                "content": str(message.get("content", "")),
            }
            for message in messages
        ]
        resolved_question = question or _last_user(normalized)
        route, assessment = self._route(task, resolved_question, len(history))
        limit = max_tokens or self._settings.gateway_request_max_tokens
        prompt_tokens = estimate_messages_tokens(normalized)
        if self._usage is not None:
            try:
                self._usage.check_budget(prompt_tokens + limit)
            except TokenBudgetExceededError as exc:
                raise ProviderError(str(exc)) from exc

        cache_key = self._completion_key(normalized, route.primary_model, task, limit, json_mode)
        if self._cache is not None and use_cache and cache_key is not None:
            cached = await self._cache.get_json("completion", cache_key)
            hit = self._completion_from_cache(cached, route, task, assessment, prompt_tokens)
            if hit is not None:
                self._record_result(hit)
                return hit

            async with self._cache.single_flight(
                cache_key, wait_seconds=self._settings.cache_lock_wait_seconds
            ) as leader:
                if not leader:
                    cached = await self._cache.wait_for_json(
                        "completion",
                        cache_key,
                        timeout_seconds=self._settings.cache_lock_wait_seconds,
                    )
                else:
                    # Another process may have filled the key while we queued.
                    cached = await self._cache.get_json("completion", cache_key)
                hit = self._completion_from_cache(cached, route, task, assessment, prompt_tokens)
                if hit is not None:
                    self._record_result(hit)
                    return hit
                result = await self._generate(
                    normalized,
                    route=route,
                    assessment=assessment,
                    task=task,
                    prompt_tokens=prompt_tokens,
                    limit=limit,
                    json_mode=json_mode,
                )
                await self._cache.set_json(
                    cache_key,
                    {
                        "text": result.text,
                        "model": result.model,
                        "promptTokens": result.prompt_tokens,
                        "completionTokens": result.completion_tokens,
                    },
                    ttl_seconds=self._settings.cache_exact_ttl_seconds,
                    dependencies=dependencies,
                )
                return result

        return await self._generate(
            normalized,
            route=route,
            assessment=assessment,
            task=task,
            prompt_tokens=prompt_tokens,
            limit=limit,
            json_mode=json_mode,
        )

    async def stream(
        self,
        messages: Sequence[Mapping[str, str]],
        *,
        task: str = "answer",
        question: str | None = None,
    ) -> AsyncIterator[str]:
        started = time.perf_counter()
        normalized = [
            {
                "role": str(message.get("role", "user")),
                "content": str(message.get("content", "")),
            }
            for message in messages
        ]
        resolved_question = question or _last_user(normalized)
        route, _ = self._route(task, resolved_question, 0)
        limit = self._settings.ai_max_tokens
        prompt_tokens = estimate_messages_tokens(normalized)
        if self._usage is not None:
            try:
                self._usage.check_budget(prompt_tokens + limit)
            except TokenBudgetExceededError as exc:
                raise ProviderError(str(exc)) from exc

        cache_key = self._completion_key(normalized, route.primary_model, task, limit, False)
        if self._cache is not None and cache_key is not None:
            cached = await self._cache.get_json("completion", cache_key)
            hit = self._completion_from_cache(cached, route, task, None, prompt_tokens)
            if hit is not None:
                self._record_completion(
                    model=hit.model,
                    task=task,
                    complexity=route.complexity,
                    prompt_tokens=hit.prompt_tokens,
                    completion_tokens=hit.completion_tokens,
                    latency_ms=0,
                    attempts=0,
                    fallback_used=False,
                    cache_tier="exact",
                )
                for piece in _pieces(hit.text):
                    yield piece
                return

        models = _dedupe((route.primary_model, *route.fallback_models))
        collected: list[str] = []
        last_error: ProviderError | None = None
        for index, model in enumerate(models):
            breaker = self._breaker(model)
            if breaker is not None and not breaker.allow():
                continue
            generator = self._stream_model(model, normalized)
            try:
                first = await generator.__anext__()
            except StopAsyncIteration:
                last_error = ProviderError("The model returned an empty response.")
                continue
            except ProviderError as exc:
                last_error = exc
                if breaker is not None and _retryable(exc):
                    breaker.record_failure()
                continue
            if breaker is not None:
                breaker.record_success()
            collected.append(first)
            yield first
            try:
                async for token in generator:
                    collected.append(token)
                    yield token
            except ProviderError:
                record_event(
                    "error",
                    "llm",
                    "error",
                    task=task,
                    reason="stream_interrupted",
                )
                raise
            text = "".join(collected)
            if self._usage is not None:
                self._usage.record_call(
                    model=model,
                    task=task,
                    prompt_tokens=prompt_tokens,
                    completion_tokens=estimate_tokens(text),
                    fallback_used=index > 0,
                )
            self._record_completion(
                model=model,
                task=task,
                complexity=route.complexity,
                prompt_tokens=prompt_tokens,
                completion_tokens=estimate_tokens(text),
                latency_ms=round((time.perf_counter() - started) * 1000),
                attempts=0,
                fallback_used=index > 0,
                cache_tier="none",
            )
            return
        record_event(
            "error",
            "llm",
            "error",
            task=task,
            reason="provider_unavailable",
        )
        raise last_error or ProviderError("All model providers are temporarily unavailable.")

    async def probe(self) -> ProbeResult:
        started = time.perf_counter()
        host = self._settings.public_provider_host()
        try:
            async with httpx.AsyncClient(
                timeout=httpx.Timeout(8.0, connect=4.0),
                transport=self._transport,
            ) as client:
                if self._settings.ai_provider == "ollama":
                    base = self._settings.base_url
                    url = f"{base}/tags" if base.endswith("/api") else f"{base}/api/tags"
                else:
                    base = self._settings.base_url
                    url = f"{base}/models" if base.endswith("/v1") else f"{base}/v1/models"
                response = await client.get(url, headers=self._headers())

            latency_ms = round((time.perf_counter() - started) * 1000)
            if response.status_code != 200:
                return ProbeResult(
                    ok=False,
                    latency_ms=latency_ms,
                    provider=self._settings.ai_provider,
                    model=self._settings.model,
                    model_available=None,
                    host=host,
                    error=f"Provider returned HTTP {response.status_code}.",
                )

            payload = response.json()
            models = self._model_names(payload)
            model = self._settings.model
            available = any(
                name == model or name.startswith(f"{model}:") or name == f"{model}:latest"
                for name in models
            )
            return ProbeResult(
                ok=True,
                latency_ms=latency_ms,
                provider=self._settings.ai_provider,
                model=model,
                model_available=available,
                host=host,
            )
        except (httpx.HTTPError, ValueError):
            return ProbeResult(
                ok=False,
                latency_ms=round((time.perf_counter() - started) * 1000),
                provider=self._settings.ai_provider,
                model=self._settings.model,
                model_available=None,
                host=host,
                error=self._unreachable_message(),
            )

    # --- routing and policy ------------------------------------------------
    def _record_result(self, result: CompletionResult) -> None:
        self._record_completion(
            model=result.model,
            task=result.task,
            complexity=result.complexity,
            prompt_tokens=result.prompt_tokens,
            completion_tokens=result.completion_tokens,
            latency_ms=result.latency_ms,
            attempts=result.attempts,
            fallback_used=result.fallback_used,
            cache_tier=result.cache_tier or "none",
        )

    def _record_completion(
        self,
        *,
        model: str,
        task: str,
        complexity: str,
        prompt_tokens: int,
        completion_tokens: int,
        latency_ms: int,
        attempts: int,
        fallback_used: bool,
        cache_tier: str,
    ) -> None:
        record_event(
            "llm",
            "complete",
            model=model,
            task=task,
            complexity=complexity,
            prompt_tokens=prompt_tokens,
            completion_tokens=completion_tokens,
            latency_ms=latency_ms,
            attempts=attempts,
            fallback_used=fallback_used,
            cache_tier=cache_tier,
        )

    def _route(
        self,
        task: str,
        question: str,
        history_messages: int,
    ) -> tuple[ModelRoute, ComplexityAssessment | None]:
        if self._router is None:
            return (
                ModelRoute(
                    task=task,
                    complexity="fast",
                    primary_model=self._settings.model,
                    fallback_models=(),
                    reason="no router configured",
                ),
                None,
            )
        assessment = classify_complexity(
            question,
            history_messages=history_messages,
            threshold=self._settings.gateway_complexity_threshold,
        )
        return self._router.route(task, assessment), assessment

    def _completion_key(
        self,
        messages: Sequence[Mapping[str, str]],
        model: str,
        task: str,
        max_tokens: int,
        json_mode: bool,
    ) -> str | None:
        if self._cache is None:
            return None
        return self._cache.key(
            "completion",
            self._settings.ai_provider,
            model,
            task,
            float(self._settings.ai_temperature),
            max_tokens,
            json_mode,
            [dict(message) for message in messages],
        )

    def _completion_from_cache(
        self,
        cached: Mapping[str, Any] | None,
        route: ModelRoute,
        task: str,
        assessment: ComplexityAssessment | None,
        prompt_tokens: int,
    ) -> CompletionResult | None:
        if not cached:
            return None
        text = cached.get("text")
        if not isinstance(text, str) or not text:
            return None
        stored_prompt = cached.get("promptTokens")
        stored_completion = cached.get("completionTokens")
        prompt = stored_prompt if isinstance(stored_prompt, int) else prompt_tokens
        completion = stored_completion if isinstance(stored_completion, int) else 0
        if self._usage is not None:
            self._usage.record_cache_hit(
                tier="completion", prompt_tokens=prompt, completion_tokens=completion
            )
        return CompletionResult(
            text=text,
            model=str(cached.get("model", route.primary_model)),
            task=task,
            complexity=assessment.tier if assessment else "fast",
            cache_tier="exact",
            prompt_tokens=prompt,
            completion_tokens=completion,
            latency_ms=0,
            attempts=0,
            fallback_used=False,
            route_reason=route.reason,
        )

    def _breaker(self, model: str) -> Any:
        if self._breakers is None:
            return None
        return self._breakers.get(
            f"{self._settings.ai_provider}:{model}",
            failure_threshold=self._settings.gateway_circuit_failure_threshold,
            cooldown_seconds=self._settings.gateway_circuit_cooldown_seconds,
        )

    async def _generate(
        self,
        messages: Sequence[Mapping[str, str]],
        *,
        route: ModelRoute,
        assessment: ComplexityAssessment | None,
        task: str,
        prompt_tokens: int,
        limit: int,
        json_mode: bool,
    ) -> CompletionResult:
        started = time.perf_counter()
        models = _dedupe((route.primary_model, *route.fallback_models))
        last_error: ProviderError | None = None
        attempts = [0]
        for index, model in enumerate(models):
            breaker = self._breaker(model)
            if breaker is not None and not breaker.allow():
                continue
            attempts[0] = 0

            async def call(model: str = model) -> tuple[str, int | None, int | None]:
                return await self._call_model(model, messages, limit, json_mode)

            def on_retry(_attempt: int, _exc: Exception, _delay: float) -> None:
                attempts[0] += 1

            try:
                text, reported_prompt, reported_completion = await retry_async(
                    call,
                    self._retry,
                    should_retry=_retryable,
                    on_retry=on_retry,
                )
            except ProviderError as exc:
                last_error = exc
                if breaker is not None and _retryable(exc):
                    breaker.record_failure()
                continue
            except Exception as exc:  # defensive: provider code should only raise ProviderError
                last_error = ProviderError("The model provider failed unexpectedly.")
                if breaker is not None:
                    breaker.record_failure()
                _ = exc
                continue

            if breaker is not None:
                breaker.record_success()
            prompt_used = reported_prompt if reported_prompt is not None else prompt_tokens
            completion_used = (
                reported_completion if reported_completion is not None else estimate_tokens(text)
            )
            if self._usage is not None:
                self._usage.record_call(
                    model=model,
                    task=task,
                    prompt_tokens=prompt_used,
                    completion_tokens=completion_used,
                    retries=attempts[0],
                    fallback_used=index > 0,
                )
            result = CompletionResult(
                text=text,
                model=model,
                task=task,
                complexity=assessment.tier if assessment else "fast",
                cache_tier=None,
                prompt_tokens=prompt_used,
                completion_tokens=completion_used,
                latency_ms=round((time.perf_counter() - started) * 1000),
                attempts=attempts[0] + 1,
                fallback_used=index > 0,
                route_reason=route.reason,
            )
            self._record_result(result)
            return result
        record_event(
            "error",
            "llm",
            "error",
            task=task,
            reason="provider_unavailable",
        )
        raise last_error or ProviderError("All model providers are temporarily unavailable.")

    async def _call_model(
        self,
        model: str,
        messages: Sequence[Mapping[str, str]],
        max_tokens: int,
        json_mode: bool,
    ) -> tuple[str, int | None, int | None]:
        if self._settings.ai_provider == "ollama":
            return await self._complete_ollama(model, messages, max_tokens)
        return await self._complete_openai(model, messages, max_tokens, json_mode)

    async def _stream_model(
        self, model: str, messages: Sequence[Mapping[str, str]]
    ) -> AsyncIterator[str]:
        if self._settings.ai_provider == "ollama":
            async for token in self._stream_ollama(model, messages):
                yield token
            return
        async for token in self._stream_openai(model, messages):
            yield token

    # --- provider calls ----------------------------------------------------
    def _headers(self) -> dict[str, str]:
        headers = {"Content-Type": "application/json"}
        key = (
            self._settings.groq_api_key
            if self._settings.ai_provider == "groq"
            else self._settings.ai_api_key
        )
        if key:
            headers["Authorization"] = f"Bearer {key}"
        return headers

    def _unreachable_message(self) -> str:
        host = self._settings.public_provider_host()
        if self._settings.ai_provider == "ollama":
            return (
                f"Could not reach Ollama at {host}. Start Ollama and run "
                f'"ollama pull {self._settings.model}", or set AI_BASE_URL to a '
                "reachable OpenAI-compatible endpoint."
            )
        if self._settings.ai_provider == "groq":
            return f"Could not reach Groq at {host}. Check GROQ_API_KEY and network access."
        return f"Could not reach the AI provider at {host}. Check AI_BASE_URL and network access."

    async def _stream_ollama(
        self, model: str, messages: Sequence[Mapping[str, str]]
    ) -> AsyncIterator[str]:
        base = self._settings.base_url
        url = f"{base}/chat" if base.endswith("/api") else f"{base}/api/chat"
        payload = {
            "model": model,
            "messages": [dict(message) for message in messages],
            "stream": True,
            "options": {
                "temperature": self._settings.ai_temperature,
                "num_predict": self._settings.ai_max_tokens,
            },
        }
        timeout = httpx.Timeout(self._settings.request_timeout_seconds, connect=5.0)

        try:
            async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
                async with client.stream(
                    "POST", url, json=payload, headers=self._headers()
                ) as response:
                    if response.status_code != 200:
                        detail = await self._read_error(response)
                        if response.status_code == 404:
                            raise ProviderHTTPError(
                                f'Ollama does not have the model "{model}". '
                                f"Run: ollama pull {model}",
                                status_code=404,
                                retryable=False,
                            )
                        suffix = f": {detail}" if detail else ""
                        raise ProviderHTTPError(
                            f"Ollama returned HTTP {response.status_code}{suffix}",
                            status_code=response.status_code,
                            retryable=response.status_code in _RETRY_STATUSES,
                        )

                    async for line in response.aiter_lines():
                        if not line.strip():
                            continue
                        try:
                            event = json.loads(line)
                        except json.JSONDecodeError:
                            continue
                        if not isinstance(event, dict):
                            continue
                        error = event.get("error")
                        if error:
                            raise ProviderError(f"Ollama error: {error}")
                        message = event.get("message")
                        content = message.get("content") if isinstance(message, dict) else None
                        if isinstance(content, str) and content:
                            yield content
        except httpx.ConnectError as exc:
            raise ProviderTransportError(self._unreachable_message()) from exc
        except httpx.TimeoutException as exc:
            raise ProviderTransportError("The model provider timed out.") from exc
        except httpx.HTTPError as exc:
            raise ProviderError("The provider connection failed mid-stream.") from exc

    async def _stream_openai(
        self, model: str, messages: Sequence[Mapping[str, str]]
    ) -> AsyncIterator[str]:
        base = self._settings.base_url
        url = f"{base}/chat/completions" if base.endswith("/v1") else f"{base}/v1/chat/completions"
        payload = {
            "model": model,
            "messages": [dict(message) for message in messages],
            "stream": True,
            "temperature": self._settings.ai_temperature,
            "max_tokens": self._settings.ai_max_tokens,
        }
        timeout = httpx.Timeout(self._settings.request_timeout_seconds, connect=5.0)

        try:
            async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
                async with client.stream(
                    "POST", url, json=payload, headers=self._headers()
                ) as response:
                    if response.status_code != 200:
                        detail = await self._read_error(response)
                        suffix = f": {detail}" if detail else ""
                        raise ProviderHTTPError(
                            f"AI provider returned HTTP {response.status_code}{suffix}",
                            status_code=response.status_code,
                            retryable=response.status_code in _RETRY_STATUSES,
                        )

                    async for line in response.aiter_lines():
                        trimmed = line.strip()
                        if not trimmed.startswith("data:"):
                            continue
                        data = trimmed[5:].strip()
                        if not data or data == "[DONE]":
                            continue
                        try:
                            event = json.loads(data)
                        except json.JSONDecodeError:
                            continue
                        if not isinstance(event, dict):
                            continue
                        error = event.get("error")
                        if isinstance(error, dict) and error.get("message"):
                            raise ProviderError(str(error["message"]))
                        choices = event.get("choices")
                        if not isinstance(choices, list) or not choices:
                            continue
                        first: Any = choices[0]
                        if not isinstance(first, dict):
                            continue
                        delta = first.get("delta")
                        content = delta.get("content") if isinstance(delta, dict) else None
                        if isinstance(content, str) and content:
                            yield content
        except httpx.ConnectError as exc:
            raise ProviderTransportError(self._unreachable_message()) from exc
        except httpx.TimeoutException as exc:
            raise ProviderTransportError("The model provider timed out.") from exc
        except httpx.HTTPError as exc:
            raise ProviderError("The provider connection failed mid-stream.") from exc

    async def _complete_ollama(
        self,
        model: str,
        messages: Sequence[Mapping[str, str]],
        max_tokens: int,
    ) -> tuple[str, int | None, int | None]:
        base = self._settings.base_url
        url = f"{base}/chat" if base.endswith("/api") else f"{base}/api/chat"
        payload = {
            "model": model,
            "messages": [dict(message) for message in messages],
            "stream": False,
            "options": {
                "temperature": self._settings.ai_temperature,
                "num_predict": max_tokens,
            },
        }
        timeout = httpx.Timeout(self._settings.request_timeout_seconds, connect=5.0)
        try:
            async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
                response = await client.post(url, json=payload, headers=self._headers())
                if response.status_code != 200:
                    detail = await self._read_error(response)
                    if response.status_code == 404:
                        raise ProviderHTTPError(
                            f'Ollama does not have the model "{model}". Run: ollama pull {model}',
                            status_code=404,
                            retryable=False,
                        )
                    suffix = f": {detail}" if detail else ""
                    raise ProviderHTTPError(
                        f"Ollama returned HTTP {response.status_code}{suffix}",
                        status_code=response.status_code,
                        retryable=response.status_code in _RETRY_STATUSES,
                    )
                body = response.json()
        except httpx.ConnectError as exc:
            raise ProviderTransportError(self._unreachable_message()) from exc
        except httpx.TimeoutException as exc:
            raise ProviderTransportError("The model provider timed out.") from exc
        except httpx.HTTPError as exc:
            raise ProviderTransportError("The provider connection failed.") from exc
        except ValueError as exc:
            raise ProviderError("The provider returned malformed JSON.") from exc

        if not isinstance(body, dict):
            raise ProviderError("The provider returned an unexpected payload.")
        error = body.get("error")
        if isinstance(error, str) and error:
            raise ProviderError(f"Ollama error: {error[:200]}")
        message = body.get("message")
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise ProviderError("The model returned an empty response.")
        prompt_tokens = body.get("prompt_eval_count")
        completion_tokens = body.get("eval_count")
        return (
            content.strip(),
            prompt_tokens if isinstance(prompt_tokens, int) else None,
            completion_tokens if isinstance(completion_tokens, int) else None,
        )

    async def _complete_openai(
        self,
        model: str,
        messages: Sequence[Mapping[str, str]],
        max_tokens: int,
        json_mode: bool,
    ) -> tuple[str, int | None, int | None]:
        base = self._settings.base_url
        url = f"{base}/chat/completions" if base.endswith("/v1") else f"{base}/v1/chat/completions"
        payload: dict[str, Any] = {
            "model": model,
            "messages": [dict(message) for message in messages],
            "stream": False,
            "temperature": self._settings.ai_temperature,
            "max_tokens": max_tokens,
        }
        if json_mode:
            payload["response_format"] = {"type": "json_object"}
        timeout = httpx.Timeout(self._settings.gateway_request_timeout_seconds, connect=5.0)
        try:
            async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
                response = await client.post(url, json=payload, headers=self._headers())
                if response.status_code == 400 and json_mode and "response_format" in payload:
                    retry = {
                        key: value for key, value in payload.items() if key != "response_format"
                    }
                    response = await client.post(url, json=retry, headers=self._headers())
                if response.status_code != 200:
                    detail = await self._read_error(response)
                    suffix = f": {detail}" if detail else ""
                    raise ProviderHTTPError(
                        f"AI provider returned HTTP {response.status_code}{suffix}",
                        status_code=response.status_code,
                        retryable=response.status_code in _RETRY_STATUSES,
                    )
                body = response.json()
        except httpx.ConnectError as exc:
            raise ProviderTransportError(self._unreachable_message()) from exc
        except httpx.TimeoutException as exc:
            raise ProviderTransportError("The model provider timed out.") from exc
        except httpx.HTTPError as exc:
            raise ProviderTransportError("The provider connection failed.") from exc
        except ValueError as exc:
            raise ProviderError("The provider returned malformed JSON.") from exc

        if not isinstance(body, dict):
            raise ProviderError("The provider returned an unexpected payload.")
        choices = body.get("choices")
        if not isinstance(choices, list) or not choices:
            raise ProviderError("The provider returned no choices.")
        first = choices[0]
        message = first.get("message") if isinstance(first, dict) else None
        content = message.get("content") if isinstance(message, dict) else None
        if not isinstance(content, str) or not content.strip():
            raise ProviderError("The model returned an empty response.")
        usage = body.get("usage")
        prompt_tokens = usage.get("prompt_tokens") if isinstance(usage, dict) else None
        completion_tokens = usage.get("completion_tokens") if isinstance(usage, dict) else None
        return (
            content.strip(),
            prompt_tokens if isinstance(prompt_tokens, int) else None,
            completion_tokens if isinstance(completion_tokens, int) else None,
        )

    @staticmethod
    def _model_names(payload: object) -> list[str]:
        if not isinstance(payload, dict):
            return []
        for key in ("models", "data"):
            entries = payload.get(key)
            if isinstance(entries, list):
                names: list[str] = []
                for entry in entries:
                    if not isinstance(entry, dict):
                        continue
                    name = entry.get("name") or entry.get("model") or entry.get("id")
                    if isinstance(name, str) and name:
                        names.append(name)
                return names
        return []

    @staticmethod
    async def _read_error(response: httpx.Response) -> str:
        try:
            data = await response.aread()
        except httpx.HTTPError:
            return ""
        return " ".join(data.decode("utf-8", "replace").split())[:300]


def _last_user(messages: Sequence[Mapping[str, str]]) -> str:
    for message in reversed(messages):
        if message.get("role") == "user":
            return str(message.get("content", ""))
    return ""


def _dedupe(models: Sequence[str]) -> tuple[str, ...]:
    return tuple(model for model in dict.fromkeys(models) if model)


def _retryable(exc: Exception) -> bool:
    if isinstance(exc, ProviderHTTPError):
        return exc.retryable
    return isinstance(exc, ProviderTransportError)


def _pieces(text: str, size: int = 48) -> list[str]:
    pieces: list[str] = []
    remaining = text
    while len(remaining) > size:
        cut = remaining.rfind(" ", 0, size + 1)
        if cut < size // 2:
            cut = size
        pieces.append(remaining[:cut])
        remaining = remaining[cut:]
    if remaining:
        pieces.append(remaining)
    return pieces
