"""LangGraph agent orchestration and durable memory.

The package is additive: the existing ``AssistantOrchestrator`` and
``ConversationStore`` keep serving ``/v1/chat``. Agent endpoints are mounted
under ``/v1/agent`` and are disabled until a strong session secret is configured.
"""

from __future__ import annotations

__all__ = ["__version__"]

__version__ = "0.1.0"
