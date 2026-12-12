"""Redaction for operational trace attributes.

Trace records must never contain secrets, request bodies, prompts, answers, or
full retrieved payloads. Callers only pass small, explicit attributes, and this
module enforces that again as a boundary: sensitive keys are dropped, strings
are collapsed and truncated, and complex objects are refused.
"""

from __future__ import annotations

import math
import re
from collections.abc import Mapping
from typing import TypeAlias

TraceValue: TypeAlias = str | int | float | bool

_CAMEL_BOUNDARY = re.compile(r"(?<!^)(?=[A-Z])")
_SENSITIVE_FRAGMENTS = (
    "secret",
    "password",
    "authorization",
    "cookie",
    "apikey",
    "credential",
    "privatekey",
)
_SENSITIVE_TOKENS = {
    "api_key",
    "access_token",
    "refresh_token",
    "session",
    "session_id",
    "dsn",
    "token",
    "key",
}
_CONTENT_TOKENS = {
    "content",
    "prompt",
    "question",
    "answer",
    "message",
    "messages",
    "body",
    "text",
    "query",
    "summary",
    "payload",
}


def _snake_case(key: str) -> str:
    return _CAMEL_BOUNDARY.sub("_", key).replace("-", "_").lower()


def _is_sensitive(normalized: str) -> bool:
    if normalized.endswith(("_tokens", "_token_count")):
        return False
    compact = normalized.replace("_", "")
    if any(fragment in compact for fragment in _SENSITIVE_FRAGMENTS):
        return True
    tokens = set(normalized.split("_"))
    if tokens & _SENSITIVE_TOKENS:
        return True
    if tokens & _CONTENT_TOKENS:
        return True
    return normalized in {"key", "url"}


def _clean_value(value: object, max_chars: int) -> TraceValue | None:
    if isinstance(value, bool):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else None
    if isinstance(value, str):
        collapsed = " ".join(value.split())
        if not collapsed:
            return None
        if len(collapsed) > max_chars:
            return collapsed[: max(0, max_chars - 3)] + "..."
        return collapsed
    return None


def sanitize_attributes(
    attributes: Mapping[str, object],
    *,
    max_value_chars: int = 160,
    max_keys: int = 24,
) -> dict[str, TraceValue]:
    """Return only safe scalar attributes with normalized keys."""
    cleaned: dict[str, TraceValue] = {}
    for raw_key, raw_value in attributes.items():
        if len(cleaned) >= max_keys:
            break
        if not isinstance(raw_key, str) or not raw_key or len(raw_key) > 64:
            continue
        normalized = _snake_case(raw_key.strip())
        if not normalized or _is_sensitive(normalized):
            continue
        value = _clean_value(raw_value, max_value_chars)
        if value is None:
            continue
        cleaned.setdefault(normalized, value)
    return cleaned


__all__ = ["TraceValue", "sanitize_attributes"]
