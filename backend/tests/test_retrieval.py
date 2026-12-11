"""Retrieval over the real, committed portfolio snapshot."""

from __future__ import annotations

from pathlib import Path

import pytest

from portfolio_ai.content import ContentStore
from portfolio_ai.retrieval import Retriever, tokenize


@pytest.fixture(scope="module")
def store() -> ContentStore:
    path = Path(__file__).resolve().parents[1] / "content" / "portfolio.json"
    return ContentStore.from_file(path)


def test_snapshot_contains_the_portfolio_projects(store: ContentStore) -> None:
    assert len(store.snapshot.projects) == 6
    assert store.summary().projects == 6
    assert store.summary().chunks >= 6


def test_crm_question_retrieves_the_crm_project(store: ContentStore) -> None:
    first = Retriever(store.chunks).projects("How did the CRM SQL copilot work?", limit=3)
    assert first[0].slug == "crm-sql-copilot"


def test_agent_question_retrieves_the_research_agent(store: ContentStore) -> None:
    ranked = Retriever(store.chunks).projects(
        "Which project uses agents with Wikipedia and ArXiv?", limit=3
    )
    assert "research-agent" in [chunk.slug for chunk in ranked]


def test_empty_query_falls_back_to_featured_projects(store: ContentStore) -> None:
    ranked = Retriever(store.chunks).projects("", limit=2)
    assert len(ranked) == 2
    assert all(chunk.featured for chunk in ranked)


def test_limits_are_respected(store: ContentStore) -> None:
    retriever = Retriever(store.chunks)
    assert len(retriever.projects("agents", limit=3)) == 3
    assert len(retriever.projects("", limit=10)) <= len(store.snapshot.projects)


def test_kind_filter_returns_only_that_kind(store: ContentStore) -> None:
    results = Retriever(store.chunks).search("evaluation", limit=5, kinds=frozenset({"principle"}))
    assert results
    assert all(item.chunk.kind == "principle" for item in results)


def test_tokenizer_drops_stop_words_and_short_tokens() -> None:
    assert tokenize("How does the RAG project work?") == ["rag"]
