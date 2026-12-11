"""Tests for citation verification and abstention."""

from __future__ import annotations

from portfolio_ai.rag.citations import (
    ABSTENTION_TEXT,
    build_citations,
    citation_accuracy,
    verify_answer,
)
from portfolio_ai.rag.models import ChunkRecord


def _chunk(identifier: str, content: str) -> ChunkRecord:
    return ChunkRecord(
        id=identifier,
        document_id="doc-1",
        document_external_id="github:demo",
        title="Demo",
        document_title="Demo repo",
        source_type="github",
        source_label="GitHub @demo",
        uri="https://example.test/demo",
        kind="github_repo",
        content=content,
        metadata={},
        token_count=10,
    )


def test_build_citations_numbers_sources() -> None:
    citations = build_citations([_chunk("a", "alpha"), _chunk("b", "beta")])
    assert [citation.index for citation in citations] == [1, 2]
    assert citations[0].chunk_id == "a"
    assert citations[0].source_type == "github"


def test_unknown_citations_are_removed() -> None:
    chunks = [_chunk("a", "alpha")]
    verified = verify_answer("Alpha is described here [1]. Beta is not [9].", chunks)
    assert not verified.abstained
    assert verified.text == "Alpha is described here [1]. Beta is not."
    assert verified.rejected_markers == (9,)
    assert [citation.index for citation in verified.citations] == [1]


def test_uncited_answer_abstains() -> None:
    verified = verify_answer("This answer has no citations.", [_chunk("a", "alpha")])
    assert verified.abstained
    assert verified.text == ABSTENTION_TEXT
    assert verified.reason == "uncited"
    assert verified.citations == ()


def test_empty_answer_abstains() -> None:
    verified = verify_answer("   ", [_chunk("a", "alpha")])
    assert verified.abstained
    assert verified.reason == "empty"


def test_citation_accuracy_is_deterministic() -> None:
    chunks = [_chunk("a", "alpha")]
    assert citation_accuracy("ok [1] and [2]", chunks) == 0.5
    assert citation_accuracy("no markers", chunks) == 0.0
    assert citation_accuracy("ok [1]", chunks) == 1.0
