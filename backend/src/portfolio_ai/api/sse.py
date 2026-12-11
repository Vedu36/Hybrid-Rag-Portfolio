"""Server-Sent Events encoding shared by the chat route."""

from __future__ import annotations

import json
from collections.abc import Mapping


def encode_sse(payload: Mapping[str, object]) -> bytes:
    body = json.dumps(payload, ensure_ascii=False, separators=(",", ":"))
    return f"data: {body}\n\n".encode()
