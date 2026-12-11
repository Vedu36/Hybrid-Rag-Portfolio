"""Deterministic lexical retrieval over the portfolio content snapshot.

This is intentionally dependency-free and inspectable. It is the retrieval
baseline; embeddings and a vector index can replace the scorer without changing
the API contract.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass

from portfolio_ai.content import Chunk

_TOKEN_RE = re.compile(r"[a-z0-9+#.]+")

_STOP_WORDS = frozenset(
    {
        "the",
        "and",
        "for",
        "with",
        "what",
        "who",
        "how",
        "does",
        "did",
        "you",
        "your",
        "are",
        "can",
        "tell",
        "about",
        "from",
        "have",
        "has",
        "this",
        "that",
        "into",
        "their",
        "they",
        "them",
        "work",
        "working",
        "project",
        "projects",
    }
)


def tokenize(value: str) -> list[str]:
    return [
        token
        for token in _TOKEN_RE.findall(value.lower())
        if len(token) > 2 and token not in _STOP_WORDS
    ]


@dataclass(frozen=True, slots=True)
class RetrievedChunk:
    chunk: Chunk
    score: float


def score_chunk(chunk: Chunk, tokens: Iterable[str]) -> float:
    text = chunk.text.lower()
    title = chunk.title.lower()
    slug = (chunk.slug or "").lower()
    score = 0.0
    for token in tokens:
        occurrences = text.count(token)
        if occurrences:
            score += 1.0 + min(occurrences, 5) * 0.1
        if token in title:
            score += 2.5
        if slug and token in slug:
            score += 1.0
    return round(score, 4)


class Retriever:
    def __init__(self, chunks: tuple[Chunk, ...]) -> None:
        self._chunks = chunks

    @property
    def chunks(self) -> tuple[Chunk, ...]:
        return self._chunks

    def search(
        self,
        query: str,
        limit: int = 5,
        kinds: frozenset[str] | None = None,
    ) -> list[RetrievedChunk]:
        tokens = tokenize(query)
        candidates = [chunk for chunk in self._chunks if kinds is None or chunk.kind in kinds]

        if not tokens:
            ordered = [chunk for chunk in candidates if chunk.featured] + [
                chunk for chunk in candidates if not chunk.featured
            ]
            return [RetrievedChunk(chunk=chunk, score=0.0) for chunk in ordered[:limit]]

        scored = [
            RetrievedChunk(chunk=chunk, score=score_chunk(chunk, tokens)) for chunk in candidates
        ]
        scored = [item for item in scored if item.score > 0]
        scored.sort(key=lambda item: (-item.score, item.chunk.id))
        return scored[:limit]

    def projects(self, query: str, limit: int = 2) -> list[Chunk]:
        """Return project chunks, matching the previous TypeScript behavior.

        An empty query falls back to featured projects first. A query that
        matches nothing still returns the highest-ranked projects so the caller
        can decide whether to disclose "no strong match".
        """
        tokens = tokenize(query)
        project_chunks = [chunk for chunk in self._chunks if chunk.kind == "project"]

        if not tokens:
            ordered = [chunk for chunk in project_chunks if chunk.featured] + [
                chunk for chunk in project_chunks if not chunk.featured
            ]
            return ordered[:limit]

        ranked = sorted(
            project_chunks,
            key=lambda chunk: (
                -score_chunk(chunk, tokens),
                not chunk.featured,
                chunk.slug or chunk.id,
            ),
        )
        return ranked[:limit]
