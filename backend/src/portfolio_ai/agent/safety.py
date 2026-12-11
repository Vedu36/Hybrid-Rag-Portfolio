"""Deny-by-default access control for agent sessions, memory, and resumes."""

from __future__ import annotations

from dataclasses import dataclass

from portfolio_ai.agent.session import SessionPrincipal

SENSITIVE_ACTIONS = frozenset({"memory_delete", "memory_purge"})


class AccessDeniedError(RuntimeError):
    """The caller is not allowed to perform the requested operation."""


@dataclass(frozen=True, slots=True)
class AccessControl:
    """Pure ownership checks shared by nodes, tools, and API handlers."""

    @staticmethod
    def require_principal(principal: SessionPrincipal | None) -> SessionPrincipal:
        if principal is None:
            raise AccessDeniedError("A verified session is required.")
        return principal

    @staticmethod
    def assert_owns(principal: SessionPrincipal, session_id: str) -> None:
        if principal.session_id != session_id:
            raise AccessDeniedError("The session does not own this resource.")

    @staticmethod
    def thread_id_for(session_id: str, conversation_id: str | None) -> str:
        return f"{session_id}:{conversation_id or 'default'}"

    @staticmethod
    def assert_thread_owned(principal: SessionPrincipal, thread_id: str) -> None:
        if not thread_id.startswith(f"{principal.session_id}:"):
            raise AccessDeniedError("The session does not own this checkpoint.")

    @staticmethod
    def is_sensitive(action: str) -> bool:
        return action in SENSITIVE_ACTIONS

    @staticmethod
    def assert_memory_visibility(visibility: str) -> None:
        if visibility not in {"visitor", "admin"}:
            raise AccessDeniedError("Unsupported memory visibility.")


__all__ = ["SENSITIVE_ACTIONS", "AccessControl", "AccessDeniedError"]
