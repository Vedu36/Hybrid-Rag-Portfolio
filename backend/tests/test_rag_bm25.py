"""Unit tests for the BM25 scorer."""

from __future__ import annotations

from portfolio_ai.rag.bm25 import TermStat, bm25_scores, top_score


def test_bm25_ranks_shorter_relevant_chunk_first() -> None:
    rows = [
        TermStat("a", "rag", term_freq=3, doc_length=10, document_frequency=2),
        TermStat("b", "rag", term_freq=3, doc_length=80, document_frequency=2),
        TermStat("c", "rag", term_freq=1, doc_length=10, document_frequency=2),
    ]
    ranked = bm25_scores(["rag"], rows, n_docs=10, avg_length=30)
    assert [chunk_id for chunk_id, _ in ranked] == ["a", "c", "b"]
    assert ranked[0][1] > ranked[1][1] > ranked[2][1]


def test_common_terms_receive_less_weight() -> None:
    rows = [
        TermStat("a", "rag", 1, 10, 1),
        TermStat("a", "project", 1, 10, 9),
    ]
    ranked = dict(bm25_scores(["rag", "project"], rows, n_docs=10, avg_length=10))
    assert ranked["a"] > 0
    rare = bm25_scores(["rag"], [rows[0]], n_docs=10, avg_length=10)[0][1]
    common = bm25_scores(["project"], [rows[1]], n_docs=10, avg_length=10)
    assert common == [] or common[0][1] < rare


def test_bm25_handles_empty_inputs() -> None:
    assert bm25_scores([], [], n_docs=0, avg_length=0) == []
    assert bm25_scores(["rag"], [], n_docs=0, avg_length=1) == []
    assert top_score([]) == 0.0
