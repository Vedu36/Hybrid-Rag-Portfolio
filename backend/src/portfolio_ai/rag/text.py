"""Text normalization, stable hashing, tokenization, and contextual chunking."""

from __future__ import annotations

import hashlib
import re
from collections import Counter
from dataclasses import dataclass, field
from typing import Any

_TOKEN_RE = re.compile(r"[a-z0-9+#]+")
_SENTENCE_RE = re.compile(r"(?<=[.!?])\s+")
_HEADING_RE = re.compile(r"^(#{1,6})\s+(.+)$")
_CONTROL_RE = re.compile(r"[\x00-\x08\x0b\x0c\x0e-\x1f\x7f]")

STOP_WORDS = frozenset(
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
        "was",
        "were",
        "will",
        "would",
        "there",
        "here",
        "which",
        "when",
        "where",
        "why",
        "its",
        "his",
        "her",
        "our",
        "but",
        "not",
        "all",
        "any",
        "use",
        "used",
        "using",
        "also",
        "more",
        "most",
        "some",
        "such",
        "than",
        "then",
        "these",
        "those",
    }
)


@dataclass(frozen=True, slots=True)
class TextBlock:
    """A section of a document, optionally introduced by a heading."""

    text: str
    heading: str | None = None
    metadata: dict[str, str] = field(default_factory=dict)


@dataclass(frozen=True, slots=True)
class ChunkDraft:
    index: int
    kind: str
    title: str
    content: str
    content_hash: str
    token_count: int
    metadata: dict[str, str]


@dataclass(frozen=True, slots=True)
class DocumentDraft:
    external_id: str
    title: str
    uri: str | None
    content_hash: str
    metadata: dict[str, str]
    chunks: tuple[ChunkDraft, ...]


def normalize_text(value: str) -> str:
    """Normalize line endings and control characters without rewriting prose."""
    text = value.replace("\r\n", "\n").replace("\r", "\n")
    text = _CONTROL_RE.sub("", text)
    lines = [line.rstrip() for line in text.split("\n")]
    collapsed: list[str] = []
    blank_run = 0
    for line in lines:
        if not line.strip():
            blank_run += 1
            if blank_run > 1:
                continue
            collapsed.append("")
        else:
            blank_run = 0
            collapsed.append(re.sub(r"[ \t]+", " ", line))
    return "\n".join(collapsed).strip()


def content_hash(value: str) -> str:
    """Return a stable SHA-256 of normalized text."""
    return hashlib.sha256(normalize_text(value).encode("utf-8")).hexdigest()


def sha256_text(value: str) -> str:
    return hashlib.sha256(value.encode("utf-8")).hexdigest()


def tokenize(value: str) -> list[str]:
    """Lowercase tokens used for BM25. Stop words are removed at query time."""
    return [token for token in _TOKEN_RE.findall(value.lower()) if len(token) >= 2]


def query_terms(value: str) -> list[str]:
    seen: dict[str, None] = {}
    for token in tokenize(value):
        if token in STOP_WORDS:
            continue
        seen.setdefault(token, None)
    return list(seen)


def term_frequencies(value: str) -> dict[str, int]:
    return dict(Counter(tokenize(value)))


def _sentence_pieces(text: str) -> list[str]:
    sentences = [part.strip() for part in _SENTENCE_RE.split(text) if part.strip()]
    return sentences or [text.strip()]


def _hard_split(text: str, max_chars: int) -> list[str]:
    """Split text that has no sentence boundary without dropping content."""
    pieces: list[str] = []
    remaining = text.strip()
    while len(remaining) > max_chars:
        window = remaining[:max_chars]
        cut = window.rfind(" ")
        if cut < max_chars // 2:
            cut = max_chars
        pieces.append(remaining[:cut].strip())
        remaining = remaining[cut:].lstrip()
    if remaining:
        pieces.append(remaining)
    return pieces


def _split_block(text: str, max_chars: int) -> list[str]:
    pieces: list[str] = []
    for paragraph in re.split(r"\n{2,}", text):
        paragraph = paragraph.strip()
        if not paragraph:
            continue
        for sentence in _sentence_pieces(paragraph):
            if len(sentence) > max_chars:
                pieces.extend(_hard_split(sentence, max_chars))
            else:
                pieces.append(sentence)
    return pieces


def _tail_overlap(pieces: list[str], overlap_chars: int) -> list[str]:
    if overlap_chars <= 0:
        return []
    tail: list[str] = []
    total = 0
    for piece in reversed(pieces):
        if tail and total + len(piece) > overlap_chars:
            break
        tail.append(piece)
        total += len(piece)
        if total >= overlap_chars:
            break
    return list(reversed(tail))


def chunk_blocks(
    blocks: list[TextBlock],
    *,
    document_title: str,
    kind: str,
    max_chars: int = 1200,
    overlap_chars: int = 150,
) -> tuple[ChunkDraft, ...]:
    """Build deterministic, contextual chunks from headed text blocks.

    Each chunk carries its document title and section heading in both the
    indexed text and metadata. Repeated chunks inside one document are dropped by
    content hash. The returned indexes are contiguous after deduplication.
    """
    drafts: list[ChunkDraft] = []
    seen_hashes: set[str] = set()

    for block in blocks:
        heading = (block.heading or "").strip()
        title = heading or document_title
        pieces = _split_block(normalize_text(block.text), max_chars)
        if not pieces:
            continue

        batch: list[str] = []
        batch_len = 0
        batches: list[list[str]] = []

        for piece in pieces:
            if batch and batch_len + len(piece) + 1 > max_chars:
                batches.append(batch)
                batch = _tail_overlap(batch, overlap_chars)
                batch_len = sum(len(item) for item in batch)
            batch.append(piece)
            batch_len += len(piece) + 1
        if batch:
            batches.append(batch)

        for batch in batches:
            body = " ".join(batch).strip()
            if len(body) < 20:
                continue
            context = f"{document_title} — {heading}\n" if heading else f"{document_title}\n"
            content = f"{context}{body}"
            digest = content_hash(content)
            if digest in seen_hashes:
                continue
            seen_hashes.add(digest)
            metadata = {**block.metadata}
            if heading:
                metadata["section"] = heading
            drafts.append(
                ChunkDraft(
                    index=len(drafts),
                    kind=kind,
                    title=title[:200],
                    content=content,
                    content_hash=digest,
                    token_count=max(1, len(tokenize(content))),
                    metadata=metadata,
                )
            )

    if not drafts:
        body = normalize_text("\n\n".join(block.text for block in blocks))
        if body:
            content = f"{document_title}\n{body}"
            drafts.append(
                ChunkDraft(
                    index=0,
                    kind=kind,
                    title=document_title[:200],
                    content=content,
                    content_hash=content_hash(content),
                    token_count=max(1, len(tokenize(content))),
                    metadata={},
                )
            )
    return tuple(drafts)


def build_document(
    *,
    external_id: str,
    title: str,
    uri: str | None,
    blocks: list[TextBlock],
    kind: str,
    metadata: dict[str, str] | None = None,
    max_chars: int = 1200,
    overlap_chars: int = 150,
) -> DocumentDraft | None:
    """Assemble a document draft and its chunks. Empty documents return None."""
    normalized = normalize_text("\n\n".join(block.text for block in blocks))
    if not normalized:
        return None
    chunks = chunk_blocks(
        blocks,
        document_title=title,
        kind=kind,
        max_chars=max_chars,
        overlap_chars=overlap_chars,
    )
    if not chunks:
        return None
    return DocumentDraft(
        external_id=external_id,
        title=title[:300],
        uri=uri,
        content_hash=content_hash(normalized),
        metadata=metadata or {},
        chunks=chunks,
    )


def markdown_blocks(text: str) -> list[TextBlock]:
    """Split markdown into headed blocks while preserving prose paragraphs."""
    normalized = normalize_text(text)
    blocks: list[TextBlock] = []
    heading: str | None = None
    buffer: list[str] = []

    def flush() -> None:
        nonlocal buffer
        body = "\n".join(buffer).strip()
        if body:
            blocks.append(TextBlock(text=body, heading=heading))
        buffer = []

    for line in normalized.split("\n"):
        match = _HEADING_RE.match(line)
        if match:
            flush()
            heading = match.group(2).strip()
            continue
        buffer.append(line)
    flush()
    return blocks


def plain_text_blocks(text: str, *, heading: str | None = None) -> list[TextBlock]:
    normalized = normalize_text(text)
    if not normalized:
        return []
    return [TextBlock(text=normalized, heading=heading)]


def merge_metadata(*sources: dict[str, Any]) -> dict[str, str]:
    """Flatten metadata into string values for JSONB containment filters."""
    merged: dict[str, str] = {}
    for source in sources:
        for key, value in source.items():
            if value is None:
                continue
            if isinstance(value, bool):
                merged[key] = "true" if value else "false"
            elif isinstance(value, (str, int, float)):
                merged[key] = str(value)[:200]
            elif isinstance(value, list):
                merged[key] = ", ".join(str(item) for item in value)[:200]
    return merged
