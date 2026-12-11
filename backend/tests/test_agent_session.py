"""Signed session tokens and ownership checks."""

from __future__ import annotations

import time

import pytest

from portfolio_ai.agent.safety import AccessControl, AccessDeniedError
from portfolio_ai.agent.session import (
    SessionError,
    SessionPrincipal,
    SessionSigner,
    parse_authorization,
)

SECRET = "a" * 32


def _signer(ttl: int = 3600) -> SessionSigner:
    return SessionSigner(SECRET, ttl_seconds=ttl)


def test_mint_and_verify_roundtrip() -> None:
    signer = _signer()
    minted = signer.mint()
    verified = signer.verify(minted.token)
    assert verified.session_id == minted.principal.session_id
    assert verified.kind == "visitor"
    assert verified.expires_at > verified.issued_at


def test_reused_session_id_extends_expiry() -> None:
    signer = _signer()
    first = signer.mint()
    second = signer.mint(session_id=first.principal.session_id)
    assert second.principal.session_id == first.principal.session_id
    assert second.principal.expires_at >= first.principal.expires_at


def test_tampered_signature_is_rejected() -> None:
    signer = _signer()
    token = signer.mint().token
    body, _, signature = token.partition(".")
    tampered = f"{body}.{signature[:-1]}{'A' if signature[-1] != 'A' else 'B'}"
    with pytest.raises(SessionError):
        signer.verify(tampered)


def test_tampered_payload_is_rejected() -> None:
    signer = _signer()
    body, _, signature = signer.mint().token.partition(".")
    tampered = f"{body[:-2]}xx.{signature}"
    with pytest.raises(SessionError):
        signer.verify(tampered)


def test_expired_token_is_rejected(monkeypatch: pytest.MonkeyPatch) -> None:
    base = int(time.time())
    monkeypatch.setattr("portfolio_ai.agent.session.time.time", lambda: base)
    signer = _signer(ttl=10)
    token = signer.mint().token
    monkeypatch.setattr("portfolio_ai.agent.session.time.time", lambda: base + 11)
    with pytest.raises(SessionError, match="expired"):
        signer.verify(token)


def test_oversized_and_malformed_tokens_are_rejected() -> None:
    signer = _signer()
    with pytest.raises(SessionError):
        signer.verify(None)
    with pytest.raises(SessionError):
        signer.verify("x" * 5000)
    with pytest.raises(SessionError):
        signer.verify("not-a-token")


def test_short_secret_is_rejected() -> None:
    with pytest.raises(ValueError):
        SessionSigner("short", ttl_seconds=60)


def test_parse_authorization_only_accepts_bearer() -> None:
    assert parse_authorization("Bearer abc") == "abc"
    assert parse_authorization("bearer abc") == "abc"
    assert parse_authorization("Basic abc") is None
    assert parse_authorization(None) is None


def test_ownership_checks_reject_cross_session_access() -> None:
    principal = SessionPrincipal.from_state("11111111-1111-1111-1111-111111111111", "visitor")
    thread = AccessControl.thread_id_for(principal.session_id, "default")
    AccessControl.assert_thread_owned(principal, thread)
    AccessControl.assert_owns(principal, principal.session_id)
    with pytest.raises(AccessDeniedError):
        AccessControl.assert_thread_owned(principal, "22222222-2222-2222-2222-222222222222:default")
    with pytest.raises(AccessDeniedError):
        AccessControl.assert_owns(principal, "22222222-2222-2222-2222-222222222222")
    with pytest.raises(AccessDeniedError):
        AccessControl.require_principal(None)


def test_sensitive_actions_cover_deletes_not_additive_writes() -> None:
    assert AccessControl.is_sensitive("memory_delete")
    assert AccessControl.is_sensitive("memory_purge")
    assert not AccessControl.is_sensitive("memory_write")
