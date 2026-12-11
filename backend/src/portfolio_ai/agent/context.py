"""Token-budgeted prompt assembly for the answer node.

The gateway already estimates tokens deterministically, so the agent reuses that
same estimator instead of introducing a second tokenizer. Trimming is newest-first
so a long conversation keeps the most recent turns and drops stale context.
"""

from __future__ import annotations

from collections.abc import Sequence

from portfolio_ai.agent.memory import MemoryItem
from portfolio_ai.agent.state import Message, ToolResultRecord
from portfolio_ai.gateway.usage import estimate_tokens


class ContextWindowManager:
    def __init__(self, *, token_budget: int, tool_max_chars: int = 4_000) -> None:
        self._token_budget = max(256, token_budget)
        self._tool_max_chars = max(200, tool_max_chars)

    def trim_history(
        self,
        messages: Sequence[Message],
        *,
        token_budget: int | None = None,
    ) -> list[Message]:
        budget = token_budget or max(256, self._token_budget // 2)
        kept: list[Message] = []
        used = 0
        for message in reversed(messages):
            cost = estimate_tokens(message.get("content", "")) + 4
            if used + cost > budget:
                break
            kept.append(message)
            used += cost
        kept.reverse()
        return kept

    def render_tool_results(self, results: Sequence[ToolResultRecord]) -> str:
        if not results:
            return ""
        budget = max(256, self._token_budget - 512)
        blocks: list[str] = []
        used = 0
        for result in results:
            label = result.get("name", "tool")
            body = (result.get("content") or result.get("error") or "").strip()
            if not body:
                continue
            body = body[: self._tool_max_chars]
            cost = estimate_tokens(body) + 8
            if used + cost > budget:
                remaining = budget - used
                if remaining <= 32:
                    break
                body = body[: remaining * 4]
                cost = estimate_tokens(body) + 8
            blocks.append(f"[{label}]\n{body}")
            used += cost
        return "\n\n".join(blocks)

    def render_memory(self, items: Sequence[MemoryItem]) -> str:
        if not items:
            return ""
        lines = [f"- ({item.tier}/{item.kind}) {item.content}" for item in items]
        text = "\n".join(lines)
        limit = max(200, self._token_budget // 4)
        if estimate_tokens(text) > limit:
            text = text[: limit * 4].rstrip()
        return text


__all__ = ["ContextWindowManager"]
