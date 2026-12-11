"""Graph behavior: checkpointing, isolation, memory routing, and HITL."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import pytest
from langgraph.checkpoint.memory import InMemorySaver
from langgraph.types import Command

from conftest import FakeGateway, FakeMemoryStore
from portfolio_ai.agent.checkpoints import AgentCheckpointError, CheckpointConfig, open_checkpointer
from portfolio_ai.agent.graph import build_agent_graph
from portfolio_ai.agent.memory import MemoryManager
from portfolio_ai.agent.nodes import AgentRuntime, sensitive_node
from portfolio_ai.agent.session import SessionPrincipal
from portfolio_ai.agent.state import AgentState, empty_state

ALICE_ID = "11111111-1111-1111-1111-111111111111"
BOB_ID = "22222222-2222-2222-2222-222222222222"
ALICE = SessionPrincipal.from_state(ALICE_ID, "visitor")


def _state(session_id: str, conversation: str, question: str) -> dict[str, Any]:
    state = empty_state()
    state.update(
        {
            "session_id": session_id,
            "principal": "visitor",
            "thread_id": f"{session_id}:{conversation}",
            "question": question,
            "messages": [{"role": "user", "content": question}],
        }
    )
    return dict(state)


def _config(session_id: str, conversation: str = "default") -> dict[str, Any]:
    return {"configurable": {"thread_id": f"{session_id}:{conversation}"}}


async def _run(
    graph: Any,
    runtime: AgentRuntime,
    session_id: str,
    question: str,
    *,
    conversation: str = "default",
) -> list[dict[str, object]]:
    events = [
        event
        async for event in graph.astream(
            _state(session_id, conversation, question),
            config=_config(session_id, conversation),
            stream_mode="custom",
        )
    ]
    return [event for event in events if isinstance(event, dict)]


def _approval_id(snapshot: Any) -> str:
    for task in snapshot.tasks:
        for item in task.interrupts:
            value = item.value
            if isinstance(value, dict) and isinstance(value.get("approvalId"), str):
                return value["approvalId"]
    raise AssertionError("no interrupt payload found")


async def test_turn_streams_deltas_and_persists(runtime: AgentRuntime) -> None:
    graph = build_agent_graph(runtime, InMemorySaver())
    events = await _run(graph, runtime, ALICE_ID, "How does the RAG pipeline work?")
    assert any(event["type"] == "route" for event in events)
    assert any(event["type"] == "delta" for event in events)
    snapshot = await graph.aget_state(_config(ALICE_ID))
    assert snapshot.values["answer"] == "A grounded answer."
    assert snapshot.values["route"] == "technical"
    assert snapshot.values["messages"][-1]["role"] == "assistant"


async def test_checkpoint_history_is_reused_across_turns(
    runtime: AgentRuntime, gateway: FakeGateway
) -> None:
    graph = build_agent_graph(runtime, InMemorySaver())
    await _run(graph, runtime, ALICE_ID, "How does the RAG pipeline work?")
    await _run(graph, runtime, ALICE_ID, "What is your experience?")
    last_prompt = gateway.calls[-1]["messages"]
    contents = [message["content"] for message in last_prompt]
    assert "A grounded answer." in contents
    assert "What is your experience?" in contents


async def test_checkpoints_are_isolated_between_sessions(runtime: AgentRuntime) -> None:
    graph = build_agent_graph(runtime, InMemorySaver())
    await _run(graph, runtime, ALICE_ID, "How does the RAG pipeline work?")
    other = await graph.aget_state(_config(BOB_ID))
    assert other.values.get("answer") is None


async def test_memory_query_answers_without_calling_the_model(
    runtime: AgentRuntime,
    gateway: FakeGateway,
    memory_manager: MemoryManager,
) -> None:
    await memory_manager.remember(
        ALICE,
        content="name: Ada",
        kind="name",
        dedup_key="profile:name",
        confidence=0.8,
    )
    graph = build_agent_graph(runtime, InMemorySaver())
    events = await _run(graph, runtime, ALICE_ID, "What do you remember about me?")
    snapshot = await graph.aget_state(_config(ALICE_ID))
    assert "name: Ada" in snapshot.values["answer"]
    assert gateway.calls == []
    assert any(event["type"] == "delta" for event in events)


async def test_memory_update_stores_explicit_statements(
    runtime: AgentRuntime,
    memory_store: FakeMemoryStore,
) -> None:
    graph = build_agent_graph(runtime, InMemorySaver())
    await _run(graph, runtime, ALICE_ID, "I prefer dark mode.")
    active = [item for item in memory_store.items.values() if item.status == "active"]
    assert any(item.kind == "preference" for item in active)


async def test_sensitive_operation_interrupts_then_denies(
    runtime: AgentRuntime,
    memory_manager: MemoryManager,
) -> None:
    item = await memory_manager.remember(
        ALICE, content="name: Ada", kind="name", dedup_key="profile:name"
    )
    graph = build_agent_graph(runtime, InMemorySaver())
    events = await _run(graph, runtime, ALICE_ID, "Forget my memory about tea")
    assert any(event["type"] == "approval_request" for event in events)
    snapshot = await graph.aget_state(_config(ALICE_ID))
    assert snapshot.next
    approval_id = _approval_id(snapshot)

    result = await graph.ainvoke(
        Command(resume={"approved": False, "approval_id": approval_id}),
        config=_config(ALICE_ID),
    )
    assert result["pending_approval"]["status"] == "denied"
    assert runtime.memory is not None
    items = await runtime.memory.list_items(ALICE)
    assert any(entry.id == item.id for entry in items)


async def test_sensitive_operation_approval_deletes_once(
    runtime: AgentRuntime,
    memory_manager: MemoryManager,
    memory_store: FakeMemoryStore,
) -> None:
    item = await memory_manager.remember(
        ALICE, content="name: Ada", kind="name", dedup_key="profile:name"
    )
    graph = build_agent_graph(runtime, InMemorySaver())
    await _run(graph, runtime, ALICE_ID, "Forget my memory about tea")
    snapshot = await graph.aget_state(_config(ALICE_ID))
    approval_id = _approval_id(snapshot)

    result = await graph.ainvoke(
        Command(resume={"approved": True, "approval_id": approval_id}),
        config=_config(ALICE_ID),
    )
    assert result["pending_approval"]["status"] == "completed"
    assert memory_store.items[item.id].status == "deleted"

    # Re-executing the node with the recorded approval must not delete again.
    audit_count = len(memory_store.audits)
    node = sensitive_node(runtime)
    replay_state: AgentState = AgentState(
        session_id=ALICE_ID,
        principal="visitor",
        thread_id=f"{ALICE_ID}:default",
        question="Forget my memory about tea",
        intent="memory_delete",
        messages=[{"role": "user", "content": "Forget my memory about tea"}],
        approvals={approval_id: result["pending_approval"]},
    )
    update = await node(replay_state)  # type: ignore[operator]
    assert "already" in update["answer"] or "Deleted" in update["answer"]
    assert len(memory_store.audits) == audit_count


async def test_mismatched_approval_id_is_treated_as_denial(
    runtime: AgentRuntime,
    memory_manager: MemoryManager,
) -> None:
    item = await memory_manager.remember(
        ALICE, content="name: Ada", kind="name", dedup_key="profile:name"
    )
    graph = build_agent_graph(runtime, InMemorySaver())
    await _run(graph, runtime, ALICE_ID, "Forget my memory about tea")
    snapshot = await graph.aget_state(_config(ALICE_ID))
    real_id = _approval_id(snapshot)

    result = await graph.ainvoke(
        Command(resume={"approved": True, "approval_id": "wrong-approval-id"}),
        config=_config(ALICE_ID),
    )
    assert result["pending_approval"]["status"] == "denied"
    assert result["pending_approval"]["approval_id"] == real_id
    items = await runtime.memory.list_items(ALICE)
    assert any(entry.id == item.id for entry in items)


async def test_missing_approval_id_is_treated_as_denial(
    runtime: AgentRuntime,
    memory_manager: MemoryManager,
) -> None:
    item = await memory_manager.remember(
        ALICE, content="name: Ada", kind="name", dedup_key="profile:name"
    )
    graph = build_agent_graph(runtime, InMemorySaver())
    await _run(graph, runtime, ALICE_ID, "Forget my memory about tea")

    result = await graph.ainvoke(
        Command(resume={"approved": True}),
        config=_config(ALICE_ID),
    )
    assert result["pending_approval"]["status"] == "denied"
    items = await runtime.memory.list_items(ALICE)
    assert any(entry.id == item.id for entry in items)


async def test_purge_clears_more_than_one_page(
    runtime: AgentRuntime,
    memory_manager: MemoryManager,
    memory_store: FakeMemoryStore,
) -> None:
    for index in range(205):
        await memory_manager.remember(
            ALICE,
            content=f"fact: item {index}",
            kind="fact",
            dedup_key=f"fact:{index}",
            confidence=0.6,
        )
    graph = build_agent_graph(runtime, InMemorySaver())
    await _run(graph, runtime, ALICE_ID, "Purge everything you remember")
    snapshot = await graph.aget_state(_config(ALICE_ID))
    approval_id = _approval_id(snapshot)

    result = await graph.ainvoke(
        Command(resume={"approved": True, "approval_id": approval_id}),
        config=_config(ALICE_ID),
    )
    assert result["pending_approval"]["status"] == "completed"
    assert result["pending_approval"]["detail"]["deleted"] == 205
    active = [item for item in memory_store.items.values() if item.status == "active"]
    assert active == []


async def test_sqlite_checkpointer_opens_and_runs(runtime: AgentRuntime, tmp_path: Path) -> None:
    config = CheckpointConfig(sqlite_path=tmp_path / "agent.sqlite")
    async with open_checkpointer(config) as saver:
        graph = build_agent_graph(runtime, saver)
        await _run(graph, runtime, ALICE_ID, "How does the RAG pipeline work?")
        snapshot = await graph.aget_state(_config(ALICE_ID))
        assert snapshot.values["answer"] == "A grounded answer."
    assert (tmp_path / "agent.sqlite").exists()


async def test_postgres_backend_requires_a_dsn() -> None:
    config = CheckpointConfig(backend="postgres", postgres_dsn=None)
    with pytest.raises(AgentCheckpointError):
        async with open_checkpointer(config):
            pass
