"""Bounded, in-memory conversation memory.

Memory is deliberately ephemeral: it is per-instance and expires. It is enough
to keep a conversation coherent and to make context ownership explicit, without
turning the portfolio into a chat-log product.
"""

from __future__ import annotations

import threading
import time
from collections import deque
from dataclasses import dataclass, field

from portfolio_ai.schemas import ChatMessage


@dataclass(slots=True)
class _Conversation:
    messages: deque[ChatMessage] = field(default_factory=deque)
    updated_at: float = 0.0


class ConversationStore:
    def __init__(
        self,
        *,
        max_conversations: int,
        ttl_seconds: int,
        max_messages: int,
    ) -> None:
        self._max_conversations = max_conversations
        self._ttl = ttl_seconds
        self._max_messages = max_messages
        self._items: dict[str, _Conversation] = {}
        self._lock = threading.Lock()

    def get(self, conversation_id: str | None) -> list[ChatMessage]:
        if not conversation_id:
            return []
        with self._lock:
            self._purge_locked()
            entry = self._items.get(conversation_id)
            if entry is None:
                return []
            entry.updated_at = time.monotonic()
            return list(entry.messages)

    def record_turn(
        self,
        conversation_id: str | None,
        user: ChatMessage,
        assistant: ChatMessage,
    ) -> None:
        if not conversation_id:
            return
        with self._lock:
            self._purge_locked()
            entry = self._items.get(conversation_id)
            if entry is None:
                entry = _Conversation()
                self._items[conversation_id] = entry
            entry.messages.append(user)
            entry.messages.append(assistant)
            while len(entry.messages) > self._max_messages:
                entry.messages.popleft()
            entry.updated_at = time.monotonic()
            self._evict_locked()

    def clear(self, conversation_id: str) -> None:
        with self._lock:
            self._items.pop(conversation_id, None)

    @property
    def count(self) -> int:
        with self._lock:
            self._purge_locked()
            return len(self._items)

    def _purge_locked(self) -> None:
        cutoff = time.monotonic() - self._ttl
        expired = [
            key
            for key, entry in self._items.items()
            if entry.updated_at and entry.updated_at < cutoff
        ]
        for key in expired:
            self._items.pop(key, None)

    def _evict_locked(self) -> None:
        while len(self._items) > self._max_conversations:
            oldest = min(self._items, key=lambda key: self._items[key].updated_at)
            self._items.pop(oldest, None)
