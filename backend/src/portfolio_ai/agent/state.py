"""Typed state and shared vocabulary for the LangGraph agent workflow.

The graph checkpoint holds *workflow* state only. Durable, user-facing memory
lives in Postgres via :mod:`portfolio_ai.agent.memory`; the two are deliberately
separate so a checkpoint restore can never resurrect deleted memory.

This module is dependency-light on purpose: it is imported by the graph, the
API layer, the memory layer, and the tests.
"""

from __future__ import annotations

from typing import Annotated, Literal, TypedDict

Intent = Literal[
    "portfolio_knowledge",
    "project_explanation",
    "technical_question",
    "memory_query",
    "memory_update",
    "memory_delete",
    "sensitive_operation",
    "unclear",
]

Route = Literal["portfolio", "project", "technical", "memory", "sensitive", "answer"]

Tier = Literal["episodic", "semantic"]

PrincipalKind = Literal["visitor", "admin"]

ApprovalStatus = Literal["pending", "approved", "denied", "completed", "failed"]


class ToolCallRecord(TypedDict):
    """A validated request to run one read-only tool."""

    name: str
    args: dict[str, object]


class ToolResultRecord(TypedDict):
    """The sanitized outcome of one tool call."""

    name: str
    ok: bool
    content: str
    latency_ms: int
    error: str | None


class Approval(TypedDict):
    """A human-in-the-loop decision bound to one sensitive operation."""

    approval_id: str
    action: str
    status: ApprovalStatus
    requested_at: str
    decided_at: str | None
    decided_by: str | None
    detail: dict[str, object]


class Message(TypedDict):
    role: str
    content: str


MAX_STATE_MESSAGES = 24


def keep_recent_messages(
    left: list[Message] | None,
    right: list[Message] | None,
) -> list[Message]:
    """Append messages but cap the transcript so checkpoints stay bounded."""
    combined = [*(left or []), *(right or [])]
    return combined[-MAX_STATE_MESSAGES:]


def merge_approvals(
    left: dict[str, Approval] | None,
    right: dict[str, Approval] | None,
) -> dict[str, Approval]:
    """Merge approval records so a resumed turn never erases prior decisions."""
    merged: dict[str, Approval] = dict(left or {})
    merged.update(right or {})
    return merged


class AgentState(TypedDict, total=False):
    """State carried between graph nodes and persisted by the checkpointer."""

    # Identity is derived from a signed session, never from request input.
    session_id: str
    principal: PrincipalKind
    thread_id: str

    messages: Annotated[list[Message], keep_recent_messages]
    question: str
    intent: Intent
    route: Route
    confidence: float

    retrieved_memory: list[dict[str, object]]
    tool_calls: list[ToolCallRecord]
    tool_results: list[ToolResultRecord]

    pending_approval: Approval | None
    approvals: Annotated[dict[str, Approval], merge_approvals]
    answer: str
    error: str | None


def empty_state() -> AgentState:
    """A fully populated initial state so nodes never branch on missing keys."""
    return AgentState(
        messages=[],
        intent="unclear",
        route="answer",
        confidence=0.0,
        retrieved_memory=[],
        tool_calls=[],
        tool_results=[],
        pending_approval=None,
        approvals={},
        answer="",
        error=None,
    )


__all__ = [
    "AgentState",
    "Approval",
    "ApprovalStatus",
    "Intent",
    "Message",
    "PrincipalKind",
    "Route",
    "Tier",
    "ToolCallRecord",
    "ToolResultRecord",
    "empty_state",
    "keep_recent_messages",
    "merge_approvals",
]
