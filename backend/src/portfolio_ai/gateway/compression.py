"""Token-aware prompt compression.

Compression here is deterministic and lossy only at the tail of low-ranked
context. It never rewrites the question or the system policy. The goal is to
keep prompts inside the configured budget without changing what the model is
allowed to answer from.
"""

from __future__ import annotations

from collections.abc import Mapping, Sequence

from portfolio_ai.gateway.usage import estimate_tokens
from portfolio_ai.rag.models import ChunkRecord

Message = dict[str, str]


def compress_history(
    messages: Sequence[Mapping[str, str]],
    *,
    max_tokens: int,
    keep_system: bool = True,
) -> list[Message]:
    """Keep the newest messages that fit the history budget."""
    if max_tokens <= 0:
        return [dict(message) for message in messages]
    system: list[Message] = []
    rest: list[Message] = []
    for message in messages:
        item = {
            "role": str(message.get("role", "user")),
            "content": str(message.get("content", "")),
        }
        if keep_system and item["role"] == "system":
            system.append(item)
        else:
            rest.append(item)

    kept: list[Message] = []
    used = 0
    for item in reversed(rest):
        cost = estimate_tokens(item["content"]) + 4
        if kept and used + cost > max_tokens:
            break
        kept.append(item)
        used += cost
    kept.reverse()
    return [*system, *kept]


def compress_context(
    chunks: Sequence[ChunkRecord],
    *,
    max_tokens: int,
) -> list[ChunkRecord]:
    """Trim context chunks to a token budget, preserving rank order.

    The first chunk is always kept. Later chunks are truncated to the remaining
    budget, and chunks that receive less than a minimal body are dropped. This
    keeps citations stable: a dropped chunk simply loses its number.
    """
    if max_tokens <= 0 or not chunks:
        return list(chunks)
    kept: list[ChunkRecord] = []
    remaining = max_tokens
    for index, chunk in enumerate(chunks):
        header_cost = 24
        body_budget_chars = max(0, (remaining - header_cost) * 4)
        if index > 0 and body_budget_chars < 240:
            break
        body = chunk.content
        if len(body) > body_budget_chars:
            body = _trim(body, body_budget_chars)
        cost = estimate_tokens(body) + header_cost
        if index > 0 and cost > remaining:
            break
        kept.append(chunk if body == chunk.content else _with_content(chunk, body))
        remaining -= cost
        if remaining <= 0:
            break
    return kept or [chunks[0]]


def _with_content(chunk: ChunkRecord, content: str) -> ChunkRecord:
    from dataclasses import replace

    return replace(chunk, content=content)


def _trim(text: str, limit: int) -> str:
    if len(text) <= limit:
        return text
    cut = text.rfind(" ", 0, limit)
    return text[: cut if cut > limit // 2 else limit].rstrip() + "…"


__all__ = ["compress_context", "compress_history"]
