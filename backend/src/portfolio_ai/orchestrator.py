"""The assistant turn: retrieve, ground, stream, and remember."""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator

from portfolio_ai.cache import TTLCache
from portfolio_ai.config import Settings
from portfolio_ai.content import ContentStore
from portfolio_ai.llm import LlmGateway, ProviderError
from portfolio_ai.memory import ConversationStore
from portfolio_ai.observability import record_event
from portfolio_ai.prompt import build_system_prompt
from portfolio_ai.rag.service import RagAnswer, RagService, RagServiceError
from portfolio_ai.retrieval import RetrievedChunk, Retriever
from portfolio_ai.schemas import ChatMessage, ChatRequest

logger = logging.getLogger(__name__)


class AssistantOrchestrator:
    def __init__(
        self,
        *,
        content: ContentStore,
        cache: TTLCache[list[RetrievedChunk]],
        memory: ConversationStore,
        gateway: LlmGateway,
        settings: Settings,
        rag: RagService | None = None,
    ) -> None:
        self._content = content
        self._cache = cache
        self._memory = memory
        self._gateway = gateway
        self._settings = settings
        self._rag = rag
        self._retriever = Retriever(content.chunks)

    def reload(self, content: ContentStore) -> None:
        self._content = content
        self._retriever = Retriever(content.chunks)
        self._cache.clear()

    def _retrieve(self, query: str) -> list[RetrievedChunk]:
        key = f"{self._settings.retrieval_limit}:{query.strip().lower()}"
        cached = self._cache.get(key)
        if cached is not None:
            record_event("cache", "retrieval", "hit", hits=len(cached))
            return cached
        record_event("cache", "retrieval", "miss")
        retrieved = self._retriever.search(query, limit=self._settings.retrieval_limit)
        self._cache.set(key, retrieved)
        return retrieved

    def _conversation(self, request: ChatRequest) -> list[ChatMessage]:
        incoming = request.messages[-12:]
        if not request.conversation_id:
            return incoming

        stored = self._memory.get(request.conversation_id)
        if not stored:
            return incoming

        newest = incoming[-1]
        if stored[-1].role == newest.role and stored[-1].content == newest.content:
            return stored[-12:]
        return [*stored, newest][-12:]

    async def stream(self, request: ChatRequest) -> AsyncIterator[dict[str, object]]:
        messages = self._conversation(request)
        last_user = next(
            (message for message in reversed(messages) if message.role == "user"),
            None,
        )
        if last_user is None:
            raise ProviderError("The conversation needs a user message.")

        if self._rag is not None and self._rag.configured:
            try:
                answer = await self._rag.answer(
                    last_user.content,
                    gateway=self._gateway,
                    history=[
                        (message.role, message.content)
                        for message in messages[:-1]
                        if message.role in {"user", "assistant"}
                    ],
                )
            except RagServiceError as exc:
                logger.warning("Hybrid RAG unavailable; using lexical fallback: %s", exc)
            except ProviderError:
                raise
            else:
                async for event in self._rag_events(request, answer):
                    yield event
                self._memory.record_turn(
                    request.conversation_id,
                    last_user,
                    ChatMessage(role="assistant", content=answer.text[:4000]),
                )
                return

        async for event in self._lexical_events(request, messages, last_user):
            yield event

    async def _rag_events(
        self,
        request: ChatRequest,
        answer: RagAnswer,
    ) -> AsyncIterator[dict[str, object]]:
        yield {
            "type": "meta",
            "retrieved": [hit.id for hit in answer.result.hits],
            "provider": self._settings.ai_provider,
            "model": answer.model or self._settings.model,
            "cacheTier": answer.cache_tier,
            "promptTokens": answer.prompt_tokens,
            "completionTokens": answer.completion_tokens,
            "generationLatencyMs": answer.generation_latency_ms,
            "conversationId": request.conversation_id,
            "contentSource": "hybrid-rag",
            "retrievalMode": answer.result.retrieval_mode,
            "rerankMode": answer.result.rerank_mode,
            "promptVersion": self._settings.prompt_version,
        }
        for piece in text_pieces(answer.text):
            yield {"type": "delta", "text": piece}
        yield {
            "type": "citations",
            "citations": [citation.model_dump(by_alias=True) for citation in answer.citations],
        }
        if answer.abstained:
            yield {"type": "abstained", "reason": answer.reason or "insufficient_evidence"}
        yield {"type": "done"}

    async def _lexical_events(
        self,
        request: ChatRequest,
        messages: list[ChatMessage],
        last_user: ChatMessage,
    ) -> AsyncIterator[dict[str, object]]:
        retrieved = self._retrieve(last_user.content)
        prompt = build_system_prompt(
            self._content,
            last_user.content,
            retrieved,
            limit=self._settings.retrieval_limit,
            version=self._settings.prompt_version,
        )
        provider_messages = [
            {"role": "system", "content": prompt},
            *({"role": message.role, "content": message.content} for message in messages),
        ]

        retrieved_ids: list[str] = []
        for item in retrieved:
            identifier = item.chunk.slug or item.chunk.id
            if identifier not in retrieved_ids:
                retrieved_ids.append(identifier)

        yield {
            "type": "meta",
            "retrieved": retrieved_ids,
            "provider": self._settings.ai_provider,
            "model": self._settings.model,
            "conversationId": request.conversation_id,
            "contentSource": self._content.source,
            "retrievalMode": "lexical",
            "rerankMode": "rrf",
            "promptVersion": self._settings.prompt_version,
        }

        collected: list[str] = []
        async for delta in self._gateway.stream(provider_messages):
            collected.append(delta)
            yield {"type": "delta", "text": delta}

        answer = "".join(collected).strip()
        if not answer:
            raise ProviderError(
                "The model returned an empty response. "
                "Check the provider configuration and try again."
            )

        self._memory.record_turn(
            request.conversation_id,
            last_user,
            ChatMessage(role="assistant", content=answer[:4000]),
        )
        yield {"type": "citations", "citations": []}
        yield {"type": "done"}


def text_pieces(text: str, size: int = 48) -> list[str]:
    """Split verified text into small SSE deltas without dropping characters."""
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
