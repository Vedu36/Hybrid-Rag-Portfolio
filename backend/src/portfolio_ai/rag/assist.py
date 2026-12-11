"""Small Groq-backed helpers: query rewriting, listwise reranking, judging.

Groq is optional. Every helper falls back to a deterministic behavior so the
pipeline remains usable with local generation only. These calls are separate
from the answer model, which prevents the rewrite and rerank prompts from
becoming part of the visitor-facing answer.
"""

from __future__ import annotations

import json
import logging
import re
from collections.abc import Sequence
from typing import Any

import httpx

from portfolio_ai.config import Settings
from portfolio_ai.gateway.usage import (
    TokenBudgetExceededError,
    UsageLedger,
    estimate_messages_tokens,
    estimate_tokens,
)
from portfolio_ai.rag.models import ChunkRecord, RerankMode

logger = logging.getLogger(__name__)

_REWRITE_SYSTEM = """You rewrite a follow-up question into a standalone search query.
Rules:
- Resolve pronouns and references using the recent conversation.
- Keep project names, technologies, and numbers exactly.
- Do not answer the question. Search queries only.
- Keep it under 40 words.
Return JSON: {"query": "..."}"""

_RERANK_SYSTEM = """You rank retrieved passages by how directly they answer the query.
Rules:
- Use every passage number exactly once.
- Put the most useful passage first.
- Judges are allowed to drop passages that are clearly irrelevant by leaving them
  at the end; do not invent passage numbers.
Return JSON: {"ranking": [1, 2, 3]}"""

_JUDGE_SYSTEM = """You judge whether an answer is supported by the provided context.
Rules:
- Mark faithful only when every factual claim is stated or directly entailed by
  the context.
- Ignore style, brevity, and citation formatting.
- Do not use outside knowledge.
Return JSON: {"faithful": true, "unsupported": ["claim"]}"""


class GroqError(RuntimeError):
    """A sanitized Groq failure."""


def _clean_query(value: object, *, max_chars: int = 400) -> str | None:
    if not isinstance(value, str):
        return None
    text = " ".join(value.split())
    text = text.strip(" \t\"'`")
    if not text or len(text) > max_chars:
        return None
    return text


def _extract_content(payload: object) -> str:
    if not isinstance(payload, dict):
        raise GroqError("Groq returned an unexpected payload.")
    choices = payload.get("choices")
    if not isinstance(choices, list) or not choices:
        raise GroqError("Groq returned no choices.")
    first = choices[0]
    if not isinstance(first, dict):
        raise GroqError("Groq returned a malformed choice.")
    message = first.get("message")
    content = message.get("content") if isinstance(message, dict) else None
    if not isinstance(content, str) or not content.strip():
        raise GroqError("Groq returned an empty response.")
    return content.strip()


class GroqClient:
    def __init__(
        self,
        settings: Settings,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        model: str | None = None,
        usage: UsageLedger | None = None,
    ) -> None:
        self._settings = settings
        self._transport = transport
        self._model = model or settings.gateway_helper_model
        self._usage = usage

    @property
    def configured(self) -> bool:
        return self._settings.groq_configured

    async def complete_json(
        self,
        *,
        system: str,
        user: str,
        max_tokens: int = 400,
        task: str = "helper",
    ) -> dict[str, Any]:
        if not self._settings.groq_api_key:
            raise GroqError("Groq is not configured.")
        messages = [
            {"role": "system", "content": system},
            {"role": "user", "content": user},
        ]
        estimated = estimate_messages_tokens(messages)
        if self._usage is not None:
            try:
                self._usage.check_budget(estimated + max_tokens)
            except TokenBudgetExceededError as exc:
                raise GroqError(str(exc)) from exc
        body: dict[str, Any] = {
            "model": self._model,
            "messages": messages,
            "temperature": 0.0,
            "max_tokens": max_tokens,
            "response_format": {"type": "json_object"},
        }
        headers = {
            "Authorization": f"Bearer {self._settings.groq_api_key}",
            "Content-Type": "application/json",
        }
        timeout = httpx.Timeout(self._settings.groq_timeout_seconds, connect=5.0)
        content = await self._post(headers, body, timeout)
        try:
            parsed = json.loads(content)
        except json.JSONDecodeError as exc:
            raise GroqError("Groq returned malformed JSON.") from exc
        if not isinstance(parsed, dict):
            raise GroqError("Groq returned a non-object JSON payload.")
        if self._usage is not None:
            self._usage.record_call(
                model=self._model,
                task=task,
                prompt_tokens=estimated,
                completion_tokens=estimate_tokens(content),
            )
        return parsed

    async def _post(
        self,
        headers: dict[str, str],
        body: dict[str, Any],
        timeout: httpx.Timeout,
    ) -> str:
        url = self._settings.groq_chat_url
        try:
            async with httpx.AsyncClient(timeout=timeout, transport=self._transport) as client:
                response = await client.post(url, json=body, headers=headers)
                if response.status_code == 400 and "response_format" in body:
                    retry = {key: value for key, value in body.items() if key != "response_format"}
                    response = await client.post(url, json=retry, headers=headers)
        except httpx.TimeoutException as exc:
            raise GroqError("The Groq request timed out.") from exc
        except httpx.HTTPError as exc:
            raise GroqError("Could not reach Groq.") from exc
        if response.status_code != 200:
            raise GroqError(f"Groq returned HTTP {response.status_code}.")
        try:
            payload = response.json()
        except ValueError as exc:
            raise GroqError("Groq returned a non-JSON response.") from exc
        return _extract_content(payload)


class QueryRewriter:
    def __init__(self, client: GroqClient, *, enabled: bool = True) -> None:
        self._client = client
        self._enabled = enabled

    async def rewrite(self, question: str, history: Sequence[tuple[str, str]]) -> str:
        if not self._enabled or not self._client.configured or not history:
            return question
        recent = "\n".join(
            f"{role.capitalize()}: {content[:600]}" for role, content in history[-4:]
        )
        user = f"Recent conversation:\n{recent}\n\nFollow-up question:\n{question[:800]}"
        try:
            payload = await self._client.complete_json(
                system=_REWRITE_SYSTEM,
                user=user,
                max_tokens=120,
            )
        except GroqError:
            logger.info("Query rewrite fell back to the original question.")
            return question
        rewritten = _clean_query(payload.get("query"))
        return rewritten or question


class ListwiseReranker:
    def __init__(self, client: GroqClient, *, enabled: bool = True) -> None:
        self._client = client
        self._enabled = enabled

    async def rerank(
        self,
        query: str,
        candidates: Sequence[ChunkRecord],
    ) -> tuple[list[ChunkRecord], RerankMode]:
        """Return ranked chunks plus the mode actually used."""
        if len(candidates) <= 1 or not self._enabled or not self._client.configured:
            return (list(candidates), "rrf")
        passages = "\n\n".join(
            f"[{index}] {item.title}\n{_snippet(item.content, 480)}"
            for index, item in enumerate(candidates, start=1)
        )
        try:
            payload = await self._client.complete_json(
                system=_RERANK_SYSTEM,
                user=f"Query: {query[:800]}\n\nPassages:\n{passages}",
                max_tokens=300,
            )
        except GroqError:
            logger.info("Listwise rerank fell back to reciprocal-rank order.")
            return (list(candidates), "rrf")
        ranking = payload.get("ranking")
        if not isinstance(ranking, list):
            return (list(candidates), "rrf")
        ordered: list[ChunkRecord] = []
        seen: set[int] = set()
        for item in ranking:
            if not isinstance(item, int) or isinstance(item, bool):
                continue
            if 1 <= item <= len(candidates) and item not in seen:
                seen.add(item)
                ordered.append(candidates[item - 1])
        if not ordered:
            return (list(candidates), "rrf")
        for index, item in enumerate(candidates, start=1):
            if index not in seen:
                ordered.append(item)
        total = len(ordered)
        scored = [
            item.with_scores(rerank_score=round((total - position) / total, 6))
            for position, item in enumerate(ordered)
        ]
        return (scored, "llm")


class FaithfulnessJudge:
    def __init__(self, client: GroqClient) -> None:
        self._client = client

    @property
    def configured(self) -> bool:
        return self._client.configured

    async def judge(self, context: str, answer: str) -> tuple[bool, list[str]]:
        if not self._client.configured:
            raise GroqError("Groq is not configured for faithfulness judging.")
        payload = await self._client.complete_json(
            system=_JUDGE_SYSTEM,
            user=f"Context:\n{context[:6000]}\n\nAnswer:\n{answer[:3000]}",
            max_tokens=300,
        )
        faithful = payload.get("faithful")
        unsupported = payload.get("unsupported")
        claims = [str(item)[:200] for item in unsupported] if isinstance(unsupported, list) else []
        return (faithful is True, claims)


def _snippet(text: str, limit: int) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= limit:
        return clean
    cut = clean.rfind(" ", 0, limit)
    return clean[: cut if cut > limit // 2 else limit].rstrip() + "…"


__all__ = [
    "FaithfulnessJudge",
    "GroqClient",
    "GroqError",
    "ListwiseReranker",
    "QueryRewriter",
    "_snippet",
]
