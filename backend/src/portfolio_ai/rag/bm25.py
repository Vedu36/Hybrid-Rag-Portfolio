"""Okapi BM25 scoring over live term statistics.

Document frequencies and the average chunk length are computed from the
``rag_chunks``/``rag_chunk_terms`` tables at query time. The arithmetic lives in
Python so it is unit-testable and the SQL stays a simple, parameterized fetch.
This is real BM25; Postgres ``ts_rank`` is not used anywhere.
"""

from __future__ import annotations

import math
from collections.abc import Iterable, Sequence
from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class TermStat:
    chunk_id: str
    term: str
    term_freq: int
    doc_length: int
    document_frequency: int


def bm25_scores(
    terms: Sequence[str],
    rows: Iterable[TermStat],
    *,
    n_docs: int,
    avg_length: float,
    k1: float = 1.2,
    b: float = 0.75,
) -> list[tuple[str, float]]:
    """Return ``(chunk_id, score)`` sorted by descending BM25 score."""
    unique_terms = list(dict.fromkeys(term for term in terms if term))
    if not unique_terms or n_docs <= 0 or avg_length <= 0:
        return []

    scores: dict[str, float] = {}
    for row in rows:
        if row.term not in unique_terms or row.document_frequency <= 0:
            continue
        idf = math.log(1 + (n_docs - row.document_frequency + 0.5) / (row.document_frequency + 0.5))
        if idf <= 0:
            continue
        length_norm = k1 * (1 - b + b * (row.doc_length / avg_length))
        contribution = idf * (row.term_freq * (k1 + 1)) / (row.term_freq + length_norm)
        scores[row.chunk_id] = scores.get(row.chunk_id, 0.0) + contribution

    ranked = sorted(scores.items(), key=lambda item: (-item[1], item[0]))
    return [(chunk_id, round(score, 6)) for chunk_id, score in ranked]


def top_score(scores: Sequence[tuple[str, float]]) -> float:
    return scores[0][1] if scores else 0.0


__all__ = ["TermStat", "bm25_scores", "top_score"]
