"""Memory policy: dedup, confidence conflicts, ownership, and idempotent deletes."""

from __future__ import annotations

import pytest

from conftest import FakeMemoryStore
from portfolio_ai.agent.memory import MemoryItem, MemoryManager
from portfolio_ai.agent.repository import MemoryRepositoryError, vector_literal
from portfolio_ai.agent.safety import AccessDeniedError
from portfolio_ai.agent.session import SessionPrincipal

ALICE = SessionPrincipal.from_state("11111111-1111-1111-1111-111111111111", "visitor")
BOB = SessionPrincipal.from_state("22222222-2222-2222-2222-222222222222", "visitor")


async def _remember(
    manager: MemoryManager,
    principal: SessionPrincipal,
    content: str,
    *,
    dedup_key: str = "profile:name",
    confidence: float = 0.6,
) -> MemoryItem:
    return await manager.remember(
        principal,
        content=content,
        kind="name",
        dedup_key=dedup_key,
        confidence=confidence,
    )


async def test_same_statement_dedups_and_raises_confidence(
    memory_manager: MemoryManager,
) -> None:
    first = await _remember(memory_manager, ALICE, "name: Ada", confidence=0.4)
    second = await _remember(memory_manager, ALICE, "name: Ada", confidence=0.9)
    assert second.id == first.id
    assert second.confidence == 0.9


async def test_lower_confidence_conflict_keeps_existing(
    memory_manager: MemoryManager,
) -> None:
    first = await _remember(memory_manager, ALICE, "name: Ada", confidence=0.9)
    result = await _remember(memory_manager, ALICE, "name: Grace", confidence=0.4)
    assert result.id == first.id
    assert result.content == "name: Ada"


async def test_higher_confidence_conflict_supersedes_with_history(
    memory_manager: MemoryManager,
    memory_store: FakeMemoryStore,
) -> None:
    first = await _remember(memory_manager, ALICE, "name: Ada", confidence=0.4)
    second = await _remember(memory_manager, ALICE, "name: Grace", confidence=0.9)
    assert second.content == "name: Grace"
    assert second.supersedes_id == first.id
    assert memory_store.items[first.id].status == "archived"


async def test_confidence_is_clamped(memory_manager: MemoryManager) -> None:
    item = await _remember(memory_manager, ALICE, "name: Ada", confidence=5.0)
    assert item.confidence == 1.0


async def test_sessions_are_isolated(memory_manager: MemoryManager) -> None:
    await _remember(memory_manager, ALICE, "name: Ada")
    assert await memory_manager.recall(BOB, "name") == []
    assert len(await memory_manager.recall(ALICE, "name")) == 1


async def test_remember_registers_the_session_first(
    memory_manager: MemoryManager, memory_store: FakeMemoryStore
) -> None:
    await _remember(memory_manager, ALICE, "name: Ada")
    assert memory_store.ensured_sessions == [ALICE.session_id]


async def test_cross_session_update_is_denied(memory_manager: MemoryManager) -> None:
    item = await _remember(memory_manager, ALICE, "name: Ada")
    with pytest.raises(AccessDeniedError):
        await memory_manager.update_item(BOB, item.id, content="hacked")


async def test_cross_session_delete_does_not_touch_the_item(
    memory_manager: MemoryManager,
    memory_store: FakeMemoryStore,
) -> None:
    item = await _remember(memory_manager, ALICE, "name: Ada")
    assert await memory_manager.forget(BOB, item.id) is False
    assert memory_store.items[item.id].status == "active"


async def test_delete_is_idempotent_and_audited(memory_manager: MemoryManager) -> None:
    item = await _remember(memory_manager, ALICE, "name: Ada")
    assert await memory_manager.forget(ALICE, item.id) is True
    assert await memory_manager.forget(ALICE, item.id) is False
    outcomes = [entry["outcome"] for entry in memory_manager._store.audits]
    assert "deleted" in outcomes
    assert "already_absent" in outcomes


async def test_list_items_filters_by_status(memory_manager: MemoryManager) -> None:
    first = await _remember(memory_manager, ALICE, "name: Ada", confidence=0.4)
    await _remember(memory_manager, ALICE, "name: Grace", confidence=0.9)
    active = await memory_manager.list_items(ALICE, status="active")
    archived = await memory_manager.list_items(ALICE, status="archived")
    assert len(active) == 1
    assert archived[0].id == first.id


def test_repository_errors_are_storage_errors() -> None:
    from portfolio_ai.agent.memory import MemoryError, MemoryStorageError

    assert issubclass(MemoryRepositoryError, MemoryStorageError)
    assert issubclass(MemoryRepositoryError, MemoryError)
    with pytest.raises(MemoryRepositoryError):
        vector_literal([])
    with pytest.raises(MemoryRepositoryError):
        vector_literal([float("nan")])
    with pytest.raises(MemoryRepositoryError):
        vector_literal(["not-a-number"])  # type: ignore[list-item]
    assert vector_literal([0.1, 0.2]) == "[0.1000000,0.2000000]"
