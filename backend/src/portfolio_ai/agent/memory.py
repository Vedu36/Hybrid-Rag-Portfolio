"""Durable semantic and episodic memory, separate from graph checkpoints.

Checkpoints (see :mod:`portfolio_ai.agent.checkpoints`) capture workflow state so
an interrupted turn can resume. *Memory* is user-facing knowledge that survives
across conversations: preferences, stable facts, and episodic summaries. The two
stores never share rows, so restoring a checkpoint can never resurrect an item a
user deliberately deleted.

Only :class:`MemoryManager` contains policy (dedup, confidence, conflict
resolution, ownership). The storage backend is a small :class:`MemoryStore`
protocol so the Postgres implementation can be swapped for a test double without
touching graph nodes.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import uuid
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Protocol

from portfolio_ai.agent.safety import AccessControl, AccessDeniedError
from portfolio_ai.agent.session import SessionPrincipal
from portfolio_ai.agent.state import Tier
from portfolio_ai.rag.embeddings import EmbeddingProvider

MAX_MEMORY_CHARS = 2_000
MAX_QUERY_CHARS = 1_000

_WHITESPACE_RE = re.compile(r"\s+")


class MemoryError(RuntimeError):
    """A sanitized memory failure that is safe to return to a caller."""


class MemoryStorageError(MemoryError):
    """The durable store failed; the request can be retried later."""


class MemoryUnavailableError(MemoryError):
    """Durable memory is not configured."""


@dataclass(frozen=True, slots=True)
class MemoryItem:
    id: str
    session_id: str
    tier: Tier
    kind: str
    content: str
    dedup_key: str
    confidence: float
    visibility: str
    status: str
    supersedes_id: str | None
    created_at: str
    updated_at: str


@dataclass(frozen=True, slots=True)
class MemoryCandidate:
    """An extracted memory statement before storage policy is applied."""

    tier: Tier
    kind: str
    content: str
    dedup_key: str
    confidence: float


class MemoryStore(Protocol):
    """Async persistence boundary for memory items and the audit log."""

    async def ensure_session(self, session_id: str, *, kind: str) -> None: ...

    async def find_by_key(self, session_id: str, dedup_key: str) -> MemoryItem | None: ...

    async def insert(
        self,
        *,
        session_id: str,
        tier: Tier,
        kind: str,
        content: str,
        dedup_key: str,
        confidence: float,
        visibility: str,
        supersedes_id: str | None,
        embedding: Sequence[float],
        provenance: dict[str, object],
    ) -> MemoryItem: ...

    async def replace(
        self,
        *,
        session_id: str,
        previous_id: str,
        tier: Tier,
        kind: str,
        content: str,
        dedup_key: str,
        confidence: float,
        visibility: str,
        embedding: Sequence[float],
        provenance: dict[str, object],
    ) -> MemoryItem:
        """Archive one item and insert its successor atomically."""

    async def search(
        self,
        *,
        session_id: str,
        embedding: Sequence[float],
        tier: Tier | None,
        limit: int,
        min_score: float,
        visibility: str,
    ) -> list[MemoryItem]: ...

    async def list_items(
        self,
        *,
        session_id: str,
        tier: Tier | None,
        status: str,
        limit: int,
    ) -> list[MemoryItem]: ...

    async def get(self, session_id: str, item_id: str) -> MemoryItem | None: ...

    async def update(
        self,
        *,
        session_id: str,
        item_id: str,
        content: str,
        confidence: float,
        embedding: Sequence[float],
    ) -> MemoryItem | None: ...

    async def delete(self, session_id: str, item_id: str) -> bool: ...

    async def audit(
        self,
        *,
        session_id: str,
        action: str,
        decision: str,
        target: str | None,
        outcome: str,
        detail: dict[str, object],
    ) -> None: ...


def _normalize(text: str) -> str:
    return _WHITESPACE_RE.sub(" ", text).strip()


def _bounded_content(text: str) -> str:
    cleaned = _normalize(text).replace("\x00", "")
    if not cleaned:
        raise MemoryError("Memory content cannot be blank.")
    if len(cleaned) > MAX_MEMORY_CHARS:
        cleaned = cleaned[:MAX_MEMORY_CHARS].rstrip()
    return cleaned


def _dedup_key(kind: str, content: str) -> str:
    digest = hashlib.sha256(f"{kind}:{content.casefold()}".encode()).hexdigest()[:32]
    return f"{kind}:{digest}"


def _iso_now() -> str:
    return datetime.now(tz=UTC).isoformat()


class MemoryManager:
    """Ownership-aware policy on top of a :class:`MemoryStore`."""

    def __init__(
        self,
        store: MemoryStore,
        embeddings: EmbeddingProvider,
        *,
        top_k: int = 6,
        min_score: float = 0.2,
        max_episodic: int = 100,
    ) -> None:
        self._store = store
        self._embeddings = embeddings
        self._top_k = max(1, top_k)
        self._min_score = min_score
        self._max_episodic = max(1, max_episodic)

    async def remember(
        self,
        principal: SessionPrincipal,
        *,
        content: str,
        tier: Tier = "semantic",
        kind: str = "fact",
        dedup_key: str | None = None,
        confidence: float = 0.6,
        visibility: str = "visitor",
    ) -> MemoryItem:
        """Store one item, applying dedup and confidence-based conflict policy.

        A lower-confidence statement never overwrites a higher-confidence one.
        A conflicting statement with equal or higher confidence archives the old
        row and inserts a successor linked by ``supersedes_id``, preserving an
        auditable history instead of silently losing the previous belief.
        """
        AccessControl.require_principal(principal)
        AccessControl.assert_memory_visibility(visibility)
        text = _bounded_content(content)
        level = min(1.0, max(0.0, confidence))
        key = dedup_key or _dedup_key(kind, text)
        embedding = await self._embed(text)
        # The memory table references agent_sessions; register the verified
        # session before the first write so the insert cannot fail its FK.
        await self._store.ensure_session(principal.session_id, kind=principal.kind)

        existing = await self._store.find_by_key(principal.session_id, key)
        if existing is not None and existing.status == "active":
            if existing.content == text:
                updated = await self._store.update(
                    session_id=principal.session_id,
                    item_id=existing.id,
                    content=existing.content,
                    confidence=max(existing.confidence, level),
                    embedding=embedding,
                )
                await self._audit(principal, "memory_write", "dedup", existing.id, "unchanged")
                return updated or existing
            if level < existing.confidence:
                await self._audit(
                    principal,
                    "memory_write",
                    "conflict",
                    existing.id,
                    "kept_higher_confidence",
                )
                return existing
            item = await self._store.replace(
                session_id=principal.session_id,
                previous_id=existing.id,
                tier=tier,
                kind=kind,
                content=text,
                dedup_key=key,
                confidence=level,
                visibility=visibility,
                embedding=embedding,
                provenance={"source": "agent", "at": _iso_now()},
            )
            await self._audit(principal, "memory_write", "conflict", item.id, "superseded")
            return item

        if tier == "episodic":
            await self._enforce_episodic_cap(principal)
        item = await self._store.insert(
            session_id=principal.session_id,
            tier=tier,
            kind=kind,
            content=text,
            dedup_key=key,
            confidence=level,
            visibility=visibility,
            supersedes_id=existing.id if existing is not None else None,
            embedding=embedding,
            provenance={"source": "agent", "at": _iso_now()},
        )
        await self._audit(principal, "memory_write", "accepted", item.id, "created")
        return item

    async def _enforce_episodic_cap(self, principal: SessionPrincipal) -> None:
        """Bound episodic memory growth by removing the oldest active item.

        When a new episodic item would exceed the per-session cap, delete the
        least-recently-updated active episodic item so storage stays bounded.
        """
        active = await self._store.list_items(
            session_id=principal.session_id,
            tier="episodic",
            status="active",
            limit=self._max_episodic,
        )
        if len(active) < self._max_episodic:
            return
        # list_items is newest-first; the last element is the oldest.
        oldest = active[-1]
        await self._store.delete(principal.session_id, oldest.id)
        await self._audit(
            principal,
            "memory_write",
            "cap",
            oldest.id,
            "evicted_oldest_episodic",
        )

    async def recall(
        self,
        principal: SessionPrincipal,
        query: str,
        *,
        tier: Tier | None = None,
        limit: int | None = None,
        visibility: str = "visitor",
    ) -> list[MemoryItem]:
        AccessControl.require_principal(principal)
        AccessControl.assert_memory_visibility(visibility)
        text = _normalize(query)[:MAX_QUERY_CHARS]
        if not text:
            return []
        embedding = await self._embed(text)
        return await self._store.search(
            session_id=principal.session_id,
            embedding=embedding,
            tier=tier,
            limit=min(limit or self._top_k, self._top_k),
            min_score=self._min_score,
            visibility=visibility,
        )

    async def list_items(
        self,
        principal: SessionPrincipal,
        *,
        tier: Tier | None = None,
        status: str = "active",
        limit: int = 50,
    ) -> list[MemoryItem]:
        AccessControl.require_principal(principal)
        if status not in {"active", "archived", "deleted"}:
            raise MemoryError("Unsupported memory status.")
        return await self._store.list_items(
            session_id=principal.session_id,
            tier=tier,
            status=status,
            limit=min(max(1, limit), 200),
        )

    async def update_item(
        self,
        principal: SessionPrincipal,
        item_id: str,
        *,
        content: str | None = None,
        confidence: float | None = None,
    ) -> MemoryItem:
        AccessControl.require_principal(principal)
        existing = await self._store.get(principal.session_id, item_id)
        if existing is None:
            raise AccessDeniedError("The memory item does not exist for this session.")
        text = _bounded_content(content) if content is not None else existing.content
        level = existing.confidence if confidence is None else min(1.0, max(0.0, confidence))
        embedding = await self._embed(text)
        updated = await self._store.update(
            session_id=principal.session_id,
            item_id=item_id,
            content=text,
            confidence=level,
            embedding=embedding,
        )
        if updated is None:
            raise MemoryError("The memory item could not be updated.")
        await self._audit(principal, "memory_update", "accepted", item_id, "updated")
        return updated

    async def forget(self, principal: SessionPrincipal, item_id: str) -> bool:
        AccessControl.require_principal(principal)
        deleted = await self._store.delete(principal.session_id, item_id)
        await self._audit(
            principal,
            "memory_delete",
            "accepted",
            item_id,
            "deleted" if deleted else "already_absent",
        )
        return deleted

    async def _embed(self, text: str) -> list[float]:
        try:
            vectors = await asyncio.to_thread(self._embeddings.embed_documents, [text])
        except Exception as exc:
            raise MemoryError("The embedding provider failed.") from exc
        if not vectors or len(vectors[0]) != self._embeddings.dimensions:
            raise MemoryError("The embedding vector has an unexpected size.")
        return vectors[0]

    async def _audit(
        self,
        principal: SessionPrincipal,
        action: str,
        decision: str,
        target: str | None,
        outcome: str,
    ) -> None:
        await self._store.audit(
            session_id=principal.session_id,
            action=action,
            decision=decision,
            target=target,
            outcome=outcome,
            detail={},
        )


_NAME_PATTERNS = (
    re.compile(r"\bmy name is\s+(?P<value>.{1,120}?)[.!?]?$", re.IGNORECASE),
    re.compile(r"\bcall me\s+(?P<value>.{1,120}?)[.!?]?$", re.IGNORECASE),
)
_LOCATION_PATTERNS = (
    re.compile(r"\bi live in\s+(?P<value>.{1,120}?)[.!?]?$", re.IGNORECASE),
    re.compile(r"\bi(?:'m| am) based in\s+(?P<value>.{1,120}?)[.!?]?$", re.IGNORECASE),
)
_PREFERENCE_PATTERN = re.compile(r"\bi prefer\s+(?P<value>.{1,200}?)[.!?]?$", re.IGNORECASE)
_REMEMBER_PATTERN = re.compile(
    r"\bremember (?:that )?(?P<value>.{3,400}?)[.!?]?$",
    re.IGNORECASE,
)


def extract_candidates(text: str) -> list[MemoryCandidate]:
    """Deterministically extract explicit memory statements from one message.

    Only explicit phrasing is accepted. The extractor never guesses from
    incidental conversation, which keeps false memories out of the store.
    """
    cleaned = _normalize(text)
    if not cleaned:
        return []
    candidates: list[MemoryCandidate] = []

    def add(kind: str, value: str, key: str, confidence: float) -> None:
        content = _normalize(value)
        if content:
            candidates.append(
                MemoryCandidate(
                    tier="semantic",
                    kind=kind,
                    content=f"{kind}: {content}",
                    dedup_key=key,
                    confidence=confidence,
                )
            )

    for pattern in _NAME_PATTERNS:
        match = pattern.search(cleaned)
        if match:
            add("name", match.group("value"), "profile:name", 0.85)
            break
    for pattern in _LOCATION_PATTERNS:
        match = pattern.search(cleaned)
        if match:
            add("location", match.group("value"), "profile:location", 0.75)
            break
    preference = _PREFERENCE_PATTERN.search(cleaned)
    if preference:
        value = _normalize(preference.group("value"))
        add("preference", value, _dedup_key("preference", value.casefold()), 0.7)
    remember = _REMEMBER_PATTERN.search(cleaned)
    if remember:
        value = _normalize(remember.group("value"))
        add("fact", value, _dedup_key("fact", value.casefold()), 0.6)
    return candidates


def summarize_history(messages: Sequence[Mapping[str, str]], *, max_chars: int = 1_200) -> str:
    """Compress recent user turns into a bounded episodic summary.

    This is deterministic and local: no extra model call, no invented facts. It
    keeps the user's own words, newest last, within a character budget.
    """
    lines: list[str] = []
    total = 0
    for message in reversed(messages):
        if message.get("role") != "user":
            continue
        text = _normalize(message.get("content", ""))
        if not text:
            continue
        if total + len(text) + 3 > max_chars:
            remaining = max_chars - total - 3
            if remaining > 40:
                lines.append(text[:remaining].rstrip())
            break
        lines.append(text)
        total += len(text) + 3
    if not lines:
        return ""
    return "Earlier the visitor said: " + " | ".join(reversed(lines))


def episodic_item(summary: str) -> MemoryCandidate:
    """Build a unique episodic candidate; episodes accumulate rather than dedup."""
    text = _bounded_content(summary)
    return MemoryCandidate(
        tier="episodic",
        kind="conversation_summary",
        content=text,
        dedup_key=f"episodic:{uuid.uuid4()}",
        confidence=0.5,
    )


__all__ = [
    "MAX_MEMORY_CHARS",
    "MemoryCandidate",
    "MemoryError",
    "MemoryItem",
    "MemoryManager",
    "MemoryStorageError",
    "MemoryStore",
    "MemoryUnavailableError",
    "episodic_item",
    "extract_candidates",
    "summarize_history",
]
