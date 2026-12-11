"""Intent classification, routing, extraction, and context budgeting."""

from __future__ import annotations

import pytest

from portfolio_ai.agent.classifier import IntentClassifier
from portfolio_ai.agent.context import ContextWindowManager
from portfolio_ai.agent.memory import extract_candidates, summarize_history
from portfolio_ai.agent.router import RouteResolver

CASES = [
    ("Forget my memory about tea", "memory_delete", "sensitive"),
    ("Purge everything you remember", "sensitive_operation", "sensitive"),
    ("Remember that I prefer tea", "memory_update", "memory"),
    ("My name is Ada", "memory_update", "memory"),
    ("What do you remember about me?", "memory_query", "memory"),
    ("Explain the OpenMCP project architecture", "project_explanation", "project"),
    ("How does the RAG pipeline work?", "technical_question", "technical"),
    ("What is your experience?", "portfolio_knowledge", "portfolio"),
    ("Hello there", "unclear", "answer"),
]


@pytest.mark.parametrize(("question", "intent", "route"), CASES)
def test_classification_and_routing(question: str, intent: str, route: str) -> None:
    classification = IntentClassifier().classify(question)
    assert classification.intent == intent
    assert RouteResolver().resolve(classification.intent) == route


def test_blank_question_is_unclear() -> None:
    result = IntentClassifier().classify("   ")
    assert result.intent == "unclear"
    assert result.confidence == 0.0


def test_name_location_preference_and_fact_extraction() -> None:
    name = extract_candidates("My name is Ada Lovelace.")
    assert name[0].kind == "name"
    assert name[0].content == "name: Ada Lovelace"
    assert name[0].dedup_key == "profile:name"

    location = extract_candidates("I live in Berlin.")
    assert location[0].kind == "location"
    assert location[0].dedup_key == "profile:location"

    preference = extract_candidates("I prefer dark mode.")
    assert preference[0].kind == "preference"
    assert preference[0].dedup_key.startswith("preference:")

    fact = extract_candidates("Remember that I use uv for Python.")
    assert fact[0].kind == "fact"
    assert "uv for Python" in fact[0].content


def test_incidental_conversation_is_not_memorized() -> None:
    assert extract_candidates("Hello, how are you today?") == []
    assert extract_candidates("") == []


def test_summary_is_bounded_and_keeps_newest_turns() -> None:
    messages = [
        {"role": "user", "content": "first " + "a" * 500},
        {"role": "assistant", "content": "ignored"},
        {"role": "user", "content": "second " + "b" * 500},
    ]
    summary = summarize_history(messages, max_chars=120)
    assert summary.startswith("Earlier the visitor said:")
    assert len(summary) <= 160
    assert "second" in summary


def test_context_trims_history_to_budget() -> None:
    manager = ContextWindowManager(token_budget=300, tool_max_chars=200)
    messages = [{"role": "user", "content": f"message {index} " + "x" * 40} for index in range(5)]
    trimmed = manager.trim_history(messages, token_budget=30)
    assert 0 < len(trimmed) < len(messages)
    assert trimmed[-1] == messages[-1]


def test_context_drops_history_that_cannot_fit() -> None:
    manager = ContextWindowManager(token_budget=300, tool_max_chars=200)
    oversized = [{"role": "user", "content": "word " * 200}]
    assert manager.trim_history(oversized, token_budget=100) == []


def test_context_renders_and_bounds_tool_results() -> None:
    manager = ContextWindowManager(token_budget=300, tool_max_chars=50)
    text = manager.render_tool_results(
        [{"name": "rag_search", "ok": True, "content": "x" * 500, "latency_ms": 1, "error": None}]
    )
    assert "[rag_search]" in text
    assert len(text) < 500
