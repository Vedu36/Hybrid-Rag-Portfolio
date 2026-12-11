"""Citation extraction and abstention enforcement.

The model is asked to cite numbered context blocks. This module is the trust
boundary: only markers that map to a retrieved chunk survive. An answer with no
valid citation is replaced with the deterministic abstention text instead of
being presented as grounded.
"""

from __future__ import annotations

import re
from collections.abc import Sequence
from dataclasses import dataclass

from portfolio_ai.rag.models import ChunkRecord
from portfolio_ai.schemas import RagCitation

ABSTENTION_TEXT = (
    "I do not have enough information in the indexed sources to answer that. "
    "Try asking about a specific project, repository, or role."
)

_CITATION_RE = re.compile(r"\[\s*(\d+(?:\s*,\s*\d+)*)\s*\]")
_SPACE_RE = re.compile(r"[ \t]+")


@dataclass(frozen=True, slots=True)
class VerifiedAnswer:
    text: str
    citations: tuple[RagCitation, ...]
    abstained: bool
    reason: str | None
    rejected_markers: tuple[int, ...]


def snippet(text: str, limit: int = 280) -> str:
    clean = re.sub(r"\s+", " ", text).strip()
    if len(clean) <= limit:
        return clean
    cut = clean.rfind(" ", 0, limit)
    return clean[: cut if cut > limit // 2 else limit].rstrip() + "…"


def build_citations(chunks: Sequence[ChunkRecord]) -> list[RagCitation]:
    return [
        RagCitation(
            index=index,
            chunk_id=chunk.id,
            title=chunk.title or chunk.document_title,
            document_title=chunk.document_title,
            source_type=chunk.source_type,
            source_label=chunk.source_label,
            uri=chunk.uri,
            snippet=snippet(chunk.content),
        )
        for index, chunk in enumerate(chunks, start=1)
    ]


def _cited_indexes(answer: str) -> list[int]:
    seen: list[int] = []
    for match in _CITATION_RE.finditer(answer):
        for part in match.group(1).split(","):
            try:
                number = int(part.strip())
            except ValueError:
                continue
            if number not in seen:
                seen.append(number)
    return seen


def verify_answer(answer: str, chunks: Sequence[ChunkRecord]) -> VerifiedAnswer:
    """Strip unknown citations and abstain when no valid citation remains."""
    text = _SPACE_RE.sub(" ", answer).strip()
    if not text:
        return VerifiedAnswer(
            text=ABSTENTION_TEXT,
            citations=(),
            abstained=True,
            reason="empty",
            rejected_markers=(),
        )

    if ABSTENTION_TEXT.split(".")[0].lower() in text.lower():
        return VerifiedAnswer(
            text=ABSTENTION_TEXT,
            citations=(),
            abstained=True,
            reason="model_abstained",
            rejected_markers=(),
        )

    cited = _cited_indexes(text)
    valid = {number for number in cited if 1 <= number <= len(chunks)}
    rejected = tuple(number for number in cited if number not in valid)

    def replace(match: re.Match[str]) -> str:
        numbers: list[int] = []
        for part in match.group(1).split(","):
            try:
                number = int(part.strip())
            except ValueError:
                continue
            if number in valid and number not in numbers:
                numbers.append(number)
        return "".join(f"[{number}]" for number in numbers) if numbers else ""

    cleaned = _SPACE_RE.sub(" ", _CITATION_RE.sub(replace, text)).strip()
    cleaned = re.sub(r"\s+([.,;:!?])", r"\1", cleaned)
    if not cleaned:
        return VerifiedAnswer(
            text=ABSTENTION_TEXT,
            citations=(),
            abstained=True,
            reason="empty_after_citations",
            rejected_markers=rejected,
        )

    if not valid:
        return VerifiedAnswer(
            text=ABSTENTION_TEXT,
            citations=(),
            abstained=True,
            reason="uncited",
            rejected_markers=rejected,
        )

    citations = build_citations(chunks)
    used = [citation for citation in citations if citation.index in valid]
    return VerifiedAnswer(
        text=cleaned,
        citations=tuple(used),
        abstained=False,
        reason=None,
        rejected_markers=rejected,
    )


def citation_accuracy(answer: str, chunks: Sequence[ChunkRecord]) -> float:
    """Share of citation markers that resolve to a retrieved chunk."""
    cited = _cited_indexes(answer)
    if not cited:
        return 0.0
    valid = sum(1 for number in cited if 1 <= number <= len(chunks))
    return round(valid / len(cited), 4)


__all__ = [
    "ABSTENTION_TEXT",
    "VerifiedAnswer",
    "build_citations",
    "citation_accuracy",
    "snippet",
    "verify_answer",
]
