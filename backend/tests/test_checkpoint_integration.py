"""Postgres LangGraph checkpoint integration tests.

Skipped unless RAG_TEST_DATABASE_URL is set.

Run against the local pgvector container:
  RAG_TEST_DATABASE_URL=postgresql://postgres:postgres@127.0.0.1:55432/portfolio \
  uv run pytest tests/test_checkpoint_integration.py

These tests verify that the Postgres checkpointer (langgraph-checkpoint-postgres)
can open, run a graph turn, persist state, and resume an interrupted turn.
They do not test durable agent memory (that is covered by
test_memory_integration.py).
"""

from __future__ import annotations

import os
from pathlib import Path
from typing import Any, cast

import pytest
from langgraph.types import Command

from conftest import FakeEmbeddings, FakeGateway, FakeMemoryStore
from portfolio_ai.agent.checkpoints import CheckpointConfig, open_checkpointer
from portfolio_ai.agent.classifier import IntentClassifier
from portfolio_ai.agent.context import ContextWindowManager
from portfolio_ai.agent.graph import build_agent_graph
from portfolio_ai.agent.memory import MemoryManager
from portfolio_ai.agent.nodes import AgentRuntime
from portfolio_ai.agent.router import RouteResolver
from portfolio_ai.agent.session import SessionPrincipal
from portfolio_ai.agent.state import empty_state
from portfolio_ai.agent.tools import ToolExecutor, build_default_tools
from portfolio_ai.config import Settings
from portfolio_ai.content import ContentStore

URL = os.environ.get("RAG_TEST_DATABASE_URL")

pytestmark = pytest.mark.skipif(
    not URL,
    reason="Set RAG_TEST_DATABASE_URL to run the Postgres integration suite.",
)

ALICE_ID = "11111111-1111-1111-1111-111111111111"
ALICE = SessionPrincipal.from_state(ALICE_ID, "visitor")

CONTENT_FILE = Path(__file__).resolve().parents[1] / "content" / "portfolio.json"


def _state(session_id: str, question: str) -> dict[str, Any]:
    state = empty_state()
    state.update(
        {
            "session_id": session_id,
            "principal": "visitor",
            "thread_id": f"{session_id}:default",
            "question": question,
            "messages": [{"role": "user", "content": question}],
        }
    )
    return dict(state)


def _config(session_id: str, conversation: str = "default") -> dict[str, Any]:
    return {"configurable": {"thread_id": f"{session_id}:{conversation}"}}


async def _run(graph: Any, runtime: AgentRuntime, question: str) -> list[dict[str, object]]:
    events = [
        event
        async for event in graph.astream(
            _state(ALICE_ID, question),
            config=_config(ALICE_ID),
            stream_mode="custom",
        )
    ]
    return [event for event in events if isinstance(event, dict)]


@pytest.fixture
def runtime() -> AgentRuntime:
    settings = Settings(
        _env_file=None,
        agent_enabled=True,
        agent_session_secret="s" * 32,
        agent_checkpoint_backend="sqlite",
        agent_checkpoint_path="/tmp/test_checkpoint_integration.sqlite",
        rag_enabled=False,
        supabase_db_url=None,
        cache_backend="memory",
        service_token="test-service-token",
    )
    content = ContentStore.from_file(CONTENT_FILE)
    gateway = FakeGateway()
    memory_store = FakeMemoryStore()
    memory_manager = MemoryManager(memory_store, FakeEmbeddings(), top_k=6, min_score=0.0)
    return AgentRuntime(
        settings=settings,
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


@pytest.fixture
async def checkpointer() -> Any:
    config = CheckpointConfig(
        backend="postgres",
        postgres_dsn=cast(str, URL),
    )
    async with open_checkpointer(config) as saver:
        yield saver


async def test_postgres_checkpointer_opens_and_runs(
    runtime: AgentRuntime, checkpointer: Any
) -> None:
    """The Postgres checkpointer can open, run a graph turn, and persist state."""
    graph = build_agent_graph(runtime, checkpointer)
    events = await _run(graph, runtime, "How does the RAG pipeline work?")
    assert any(event["type"] == "route" for event in events)
    assert any(event["type"] == "delta" for event in events)
    snapshot = await graph.aget_state(_config(ALICE_ID))
    assert snapshot.values["answer"] == "A grounded answer."
    assert snapshot.values["route"] == "technical"


async def test_postgres_checkpointer_state_persists_across_turns(
    runtime: AgentRuntime, checkpointer: Any
) -> None:
    """State written in one turn is readable in a subsequent turn."""
    graph = build_agent_graph(runtime, checkpointer)
    await _run(graph, runtime, "How does the RAG pipeline work?")
    await _run(graph, runtime, "What is your experience?")
    snapshot = await graph.aget_state(_config(ALICE_ID))
    assert snapshot.values["answer"] == "A grounded answer."
    messages = snapshot.values["messages"]
    assert any(m.get("content") == "What is your experience?" for m in messages)


async def test_postgres_checkpointer_interrupt_and_resume(
    runtime: AgentRuntime, checkpointer: Any
) -> None:
    """An interrupted sensitive operation can be resumed via Command(resume=...)."""
    graph = build_agent_graph(runtime, checkpointer)

    # First turn: request a memory delete, which interrupts for approval.
    events = await _run(graph, runtime, "Forget my memory about tea")
    assert any(event["type"] == "approval_request" for event in events)
    snapshot = await graph.aget_state(_config(ALICE_ID))
    assert snapshot.next

    # Resume with approval denied.
    result = await graph.ainvoke(
        Command(resume={"approved": False, "approval_id": "test-approval-id"}),
        config=_config(ALICE_ID),
    )
    assert result["pending_approval"]["status"] == "denied"
