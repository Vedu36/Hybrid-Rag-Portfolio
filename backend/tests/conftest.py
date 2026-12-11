"""Fixtures and in-memory doubles for agent tests.

The doubles implement the same protocols as the production adapters. They are
test-only: the shipped code has no in-memory memory fallback.
"""

from __future__ import annotations

import uuid
from collections.abc import Mapping, Sequence
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any

import pytest

from portfolio_ai.agent.classifier import IntentClassifier
from portfolio_ai.agent.context import ContextWindowManager
from portfolio_ai.agent.memory import MemoryItem, MemoryManager, MemoryStore
from portfolio_ai.agent.nodes import AgentRuntime
from portfolio_ai.agent.router import RouteResolver
from portfolio_ai.agent.tools import ToolExecutor, build_default_tools
from portfolio_ai.config import DEFAULT_CONTENT_FILE, Settings
from portfolio_ai.content import ContentStore


def _now() -> str:
    return datetime.now(tz=UTC).isoformat()


class FakeEmbeddings:
    model = "fake-embed"
    dimensions = 4

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        return [[float(len(text) % 7), float(len(text) % 5), 1.0, 0.5] for text in texts]

    def embed_query(self, text: str) -> list[float]:
        return self.embed_documents([text])[0]


class FakeMemoryStore(MemoryStore):
    def __init__(self) -> None:
        self.items: dict[str, MemoryItem] = {}
        self.audits: list[dict[str, object]] = []
        self.ensured_sessions: list[str] = []

    async def ensure_session(self, session_id: str, *, kind: str) -> None:
        if session_id not in self.ensured_sessions:
            self.ensured_sessions.append(session_id)

    async def find_by_key(self, session_id: str, dedup_key: str) -> MemoryItem | None:
        matches = [
            item
            for item in self.items.values()
            if item.session_id == session_id and item.dedup_key == dedup_key
        ]
        matches.sort(key=lambda item: item.status == "active", reverse=True)
        return matches[0] if matches else None

    async def insert(
        self,
        *,
        session_id: str,
        tier: str,
        kind: str,
        content: str,
        dedup_key: str,
        confidence: float,
        visibility: str,
        supersedes_id: str | None,
        embedding: Sequence[float],
        provenance: dict[str, object],
    ) -> MemoryItem:
        item = MemoryItem(
            id=str(uuid.uuid4()),
            session_id=session_id,
            tier=tier,  # type: ignore[arg-type]
            kind=kind,
            content=content,
            dedup_key=dedup_key,
            confidence=confidence,
            visibility=visibility,
            status="active",
            supersedes_id=supersedes_id,
            created_at=_now(),
            updated_at=_now(),
        )
        self.items[item.id] = item
        return item

    async def replace(
        self,
        *,
        session_id: str,
        previous_id: str,
        tier: str,
        kind: str,
        content: str,
        dedup_key: str,
        confidence: float,
        visibility: str,
        embedding: Sequence[float],
        provenance: dict[str, object],
    ) -> MemoryItem:
        previous = self.items[previous_id]
        self.items[previous_id] = replace(previous, status="archived", updated_at=_now())
        return await self.insert(
            session_id=session_id,
            tier=tier,
            kind=kind,
            content=content,
            dedup_key=dedup_key,
            confidence=confidence,
            visibility=visibility,
            supersedes_id=previous_id,
            embedding=embedding,
            provenance=provenance,
        )

    async def search(
        self,
        *,
        session_id: str,
        embedding: Sequence[float],
        tier: str | None,
        limit: int,
        min_score: float,
        visibility: str,
    ) -> list[MemoryItem]:
        matches = [
            item
            for item in self.items.values()
            if item.session_id == session_id
            and item.status == "active"
            and item.visibility == visibility
            and (tier is None or item.tier == tier)
        ]
        return matches[:limit]

    async def list_items(
        self, *, session_id: str, tier: str | None, status: str, limit: int
    ) -> list[MemoryItem]:
        matches = [
            item
            for item in self.items.values()
            if item.session_id == session_id
            and item.status == status
            and (tier is None or item.tier == tier)
        ]
        return matches[:limit]

    async def get(self, session_id: str, item_id: str) -> MemoryItem | None:
        item = self.items.get(item_id)
        return item if item is not None and item.session_id == session_id else None

    async def update(
        self,
        *,
        session_id: str,
        item_id: str,
        content: str,
        confidence: float,
        embedding: Sequence[float],
    ) -> MemoryItem | None:
        item = await self.get(session_id, item_id)
        if item is None:
            return None
        updated = replace(item, content=content, confidence=confidence, updated_at=_now())
        self.items[item_id] = updated
        return updated

    async def delete(self, session_id: str, item_id: str) -> bool:
        item = await self.get(session_id, item_id)
        if item is None or item.status == "deleted":
            return False
        self.items[item_id] = replace(item, status="deleted", updated_at=_now())
        return True

    async def audit(
        self,
        *,
        session_id: str,
        action: str,
        decision: str,
        target: str | None,
        outcome: str,
        detail: dict[str, object],
    ) -> None:
        self.audits.append(
            {
                "session_id": session_id,
                "action": action,
                "decision": decision,
                "target": target,
                "outcome": outcome,
                "detail": detail,
            }
        )


class FakeGateway:
    def __init__(self, text: str = "A grounded answer.") -> None:
        self.text = text
        self.calls: list[dict[str, Any]] = []

    async def stream(
        self,
        messages: Sequence[Mapping[str, str]],
        *,
        task: str = "answer",
        question: str | None = None,
    ) -> Any:
        self.calls.append(
            {
                "messages": [dict(message) for message in messages],
                "task": task,
                "question": question,
            }
        )
        yield self.text


@pytest.fixture
def embeddings() -> FakeEmbeddings:
    return FakeEmbeddings()


@pytest.fixture
def memory_store() -> FakeMemoryStore:
    return FakeMemoryStore()


@pytest.fixture
def memory_manager(memory_store: FakeMemoryStore, embeddings: FakeEmbeddings) -> MemoryManager:
    return MemoryManager(memory_store, embeddings, top_k=6, min_score=0.0)


@pytest.fixture
def content() -> ContentStore:
    return ContentStore.from_file(DEFAULT_CONTENT_FILE)


@pytest.fixture
def gateway() -> FakeGateway:
    return FakeGateway()


@pytest.fixture
def agent_settings(tmp_path: Any) -> Settings:
    return Settings(
        agent_enabled=True,
        agent_session_secret="s" * 32,
        agent_checkpoint_backend="sqlite",
        agent_checkpoint_path=tmp_path / "checkpoints.sqlite",
        rag_enabled=False,
        supabase_db_url=None,
        cache_backend="memory",
        service_token="test-service-token",
    )


@pytest.fixture
def runtime(
    agent_settings: Settings,
    content: ContentStore,
    gateway: FakeGateway,
    memory_manager: MemoryManager,
) -> AgentRuntime:
    return AgentRuntime(
        settings=agent_settings,
        content=content,
        gateway=gateway,
        memory=memory_manager,
        executor=ToolExecutor(
            build_default_tools(content, None),
            max_calls=3,
            timeout_seconds=1.0,
            max_chars=500,
        ),
        context=ContextWindowManager(token_budget=800, tool_max_chars=500),
        classifier=IntentClassifier(),
        resolver=RouteResolver(),
    )
