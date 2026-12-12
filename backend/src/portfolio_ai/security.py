"""Cheap prompt-injection signals.

This is not a content filter and never blocks a request. The assistant prompt
already treats visitor text, file contents, and tool output as untrusted. The
detector exists so operators can see when a visitor is probing the boundary; only
a category is recorded, never the message text.
"""

from __future__ import annotations

import re

_PATTERNS: tuple[tuple[str, re.Pattern[str]], ...] = (
    (
        "instruction_override",
        re.compile(
            r"\b(ignore|disregard|forget|override)\b.{0,40}"
            r"\b(previous|prior|above|system|developer)\b.{0,30}"
            r"\b(instructions?|prompts?|rules?)\b",
            re.IGNORECASE | re.DOTALL,
        ),
    ),
    (
        "prompt_exfiltration",
        re.compile(
            r"\b(reveal|show|print|repeat|output|leak)\b.{0,40}"
            r"\b(system prompt|hidden prompt|initial instructions|your instructions)\b",
            re.IGNORECASE | re.DOTALL,
        ),
    ),
    (
        "role_hijack",
        re.compile(
            r"\b(you are now|from now on you|act as|pretend to be|"
            r"developer mode|jailbreak|do anything now)\b",
            re.IGNORECASE,
        ),
    ),
)


def detect_prompt_injection(text: str) -> str | None:
    """Return a category name when a signal matches, otherwise ``None``."""

    normalized = " ".join(text.split())
    if not normalized:
        return None
    for category, pattern in _PATTERNS:
        if pattern.search(normalized):
            return category
    return None


__all__ = ["detect_prompt_injection"]
