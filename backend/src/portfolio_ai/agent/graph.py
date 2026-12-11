"""Compile the LangGraph state machine for one agent session."""

from __future__ import annotations

from typing import Any, cast

from langgraph.checkpoint.base import BaseCheckpointSaver
from langgraph.graph import END, START, StateGraph

from portfolio_ai.agent.nodes import (
    AgentRuntime,
    answer_node,
    classify_node,
    memory_node,
    sensitive_node,
    tools_node,
)
from portfolio_ai.agent.state import AgentState


def _route(state: AgentState) -> str:
    route = state.get("route", "answer")
    if route == "memory":
        return "memory"
    if route == "sensitive":
        return "sensitive"
    return "tools"


def build_agent_graph(
    runtime: AgentRuntime,
    checkpointer: BaseCheckpointSaver[str],
) -> Any:
    """Build and compile the graph; the checkpointer owns persistence."""
    graph: StateGraph[AgentState, None, AgentState, AgentState] = StateGraph(AgentState)
    graph.add_node("classify", cast(Any, classify_node(runtime)))
    graph.add_node("memory", cast(Any, memory_node(runtime)))
    graph.add_node("sensitive", cast(Any, sensitive_node(runtime)))
    graph.add_node("tools", cast(Any, tools_node(runtime)))
    graph.add_node("answer", cast(Any, answer_node(runtime)))

    graph.add_edge(START, "classify")
    graph.add_conditional_edges(
        "classify",
        _route,
        {"memory": "memory", "sensitive": "sensitive", "tools": "tools"},
    )
    graph.add_edge("memory", END)
    graph.add_edge("sensitive", END)
    graph.add_edge("tools", "answer")
    graph.add_edge("answer", END)
    return graph.compile(checkpointer=checkpointer)


__all__ = ["build_agent_graph"]
