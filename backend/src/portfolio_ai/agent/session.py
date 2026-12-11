"""Server-minted, HMAC-signed visitor sessions.

Identity is never read from request bodies or query strings. The backend mints a
signed token containing a random session id, sets it as an HttpOnly cookie, and
verifies the signature on every agent request. A client can hold or replay its
own token, but it cannot forge another session's token, and API handlers never
accept a caller-supplied ``user_id`` as authentication.
"""

from __future__ import annotations

import base64
import hashlib
import hmac
import json
import time
import uuid
from dataclasses import dataclass
from typing import Any, Final, Literal, cast

COOKIE_NAME: Final = "pa_agent_session"
MAX_TOKEN_CHARS: Final = 4096
MIN_SECRET_CHARS: Final = 32


class SessionError(RuntimeError):
    """A malformed, forged, or expired session token."""


@dataclass(frozen=True, slots=True)
class SessionPrincipal:
    session_id: str
    kind: Literal["visitor", "admin"]
    issued_at: int
    expires_at: int

    @classmethod
    def from_state(cls, session_id: str, kind: str) -> SessionPrincipal:
        """Rebuild a principal from verified graph state inside a node.

        API boundaries always verify the signed token first; nodes only need the
        server-derived session id and kind, not the original timestamps.
        """
        return cls(
            session_id=session_id,
            kind="admin" if kind == "admin" else "visitor",
            issued_at=0,
            expires_at=0,
        )


@dataclass(frozen=True, slots=True)
class MintedSession:
    token: str
    principal: SessionPrincipal


def _b64encode(raw: bytes) -> str:
    return base64.urlsafe_b64encode(raw).rstrip(b"=").decode("ascii")


def _b64decode(value: str) -> bytes:
    padding = "=" * (-len(value) % 4)
    try:
        return base64.urlsafe_b64decode(value + padding)
    except (ValueError, TypeError) as exc:
        raise SessionError("The session token is not valid base64.") from exc


class SessionSigner:
    """Mint and verify versioned HMAC-SHA256 session tokens."""

    def __init__(self, secret: str, *, ttl_seconds: int) -> None:
        if len(secret) < MIN_SECRET_CHARS:
            raise ValueError(
                "AGENT_SESSION_SECRET must be at least "
                f"{MIN_SECRET_CHARS} characters. Generate one with: openssl rand -hex 32"
            )
        if ttl_seconds <= 0:
            raise ValueError("Agent session TTL must be positive.")
        self._secret = secret.encode("utf-8")
        self._ttl = ttl_seconds

    def mint(self, *, session_id: str | None = None) -> MintedSession:
        sid = session_id or str(uuid.uuid4())
        try:
            uuid.UUID(sid)
        except ValueError as exc:
            raise SessionError("Session ids must be UUIDs.") from exc
        now = int(time.time())
        expires_at = now + self._ttl
        payload = {
            "v": 1,
            "sid": sid,
            "kind": "visitor",
            "iat": now,
            "exp": expires_at,
        }
        body = _b64encode(
            json.dumps(payload, separators=(",", ":"), sort_keys=True).encode("utf-8")
        )
        signature = hmac.new(self._secret, body.encode("ascii"), hashlib.sha256).digest()
        token = f"{body}.{_b64encode(signature)}"
        principal = SessionPrincipal(
            session_id=sid,
            kind="visitor",
            issued_at=now,
            expires_at=expires_at,
        )
        return MintedSession(token=token, principal=principal)

    def verify(self, token: str | None) -> SessionPrincipal:
        if not token:
            raise SessionError("A session token is required.")
        if len(token) > MAX_TOKEN_CHARS:
            raise SessionError("The session token is too large.")
        body, separator, signature = token.partition(".")
        if not separator or not body or not signature:
            raise SessionError("The session token is malformed.")
        try:
            body_bytes = body.encode("ascii")
        except UnicodeEncodeError as exc:
            raise SessionError("The session token is malformed.") from exc
        expected = hmac.new(self._secret, body_bytes, hashlib.sha256).digest()
        try:
            provided = _b64decode(signature)
        except SessionError:
            raise
        if not hmac.compare_digest(provided, expected):
            raise SessionError("The session token signature is invalid.")
        payload = self._decode_payload(body)
        return self._principal_from_payload(payload)

    @staticmethod
    def _decode_payload(body: str) -> dict[str, Any]:
        try:
            payload = json.loads(_b64decode(body).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError) as exc:
            raise SessionError("The session token payload is invalid.") from exc
        if not isinstance(payload, dict):
            raise SessionError("The session token payload must be an object.")
        return payload

    @staticmethod
    def _principal_from_payload(payload: dict[str, Any]) -> SessionPrincipal:
        if payload.get("v") != 1:
            raise SessionError("Unsupported session token version.")
        sid = payload.get("sid")
        kind = payload.get("kind")
        issued_at = payload.get("iat")
        expires_at = payload.get("exp")
        if not isinstance(sid, str) or kind not in {"visitor", "admin"}:
            raise SessionError("The session token identity is invalid.")
        if not isinstance(issued_at, int) or not isinstance(expires_at, int):
            raise SessionError("The session token timestamps are invalid.")
        try:
            uuid.UUID(sid)
        except ValueError as exc:
            raise SessionError("The session token id is not a UUID.") from exc
        if expires_at <= int(time.time()):
            raise SessionError("The session token has expired.")
        return SessionPrincipal(
            session_id=sid,
            kind=cast(Literal["visitor", "admin"], kind),
            issued_at=issued_at,
            expires_at=expires_at,
        )


def parse_authorization(value: str | None) -> str | None:
    """Extract a bearer token without trusting any other client field."""
    if not value:
        return None
    prefix, _, token = value.partition(" ")
    if prefix.lower() != "bearer" or not token.strip():
        return None
    return token.strip()


def cookie_settings(*, secure: bool, max_age_seconds: int) -> dict[str, object]:
    """Cookie attributes that keep the token out of JavaScript."""
    return {
        "key": COOKIE_NAME,
        "httponly": True,
        "samesite": "lax",
        "secure": secure,
        "path": "/",
        "max_age": max_age_seconds,
    }


__all__ = [
    "COOKIE_NAME",
    "MintedSession",
    "SessionError",
    "SessionPrincipal",
    "SessionSigner",
    "cookie_settings",
    "parse_authorization",
]
