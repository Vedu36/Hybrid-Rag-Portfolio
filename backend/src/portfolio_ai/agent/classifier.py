"""Deterministic intent classification for the agent graph.

Classification is local and cheap so routing adds no model latency or cost. The
LLM is used later, only to write the answer. Unknown phrasing falls back to
``unclear``, which routes to general retrieval rather than guessing.
"""

from __future__ import annotations

import re
from dataclasses import dataclass

from portfolio_ai.agent.state import Intent

_MAX_QUESTION_CHARS = 2_000

_DELETE_RE = re.compile(
    r"\b(forget|delete|remove|erase|purge)\b.*\b(memory|memories|remember|everything)\b",
    re.IGNORECASE,
)
_UPDATE_PATTERNS = (
    re.compile(r"\bremember (?:that )?\S", re.IGNORECASE),
    re.compile(r"\bmy name is\b", re.IGNORECASE),
    re.compile(r"\bcall me\b", re.IGNORECASE),
    re.compile(r"\bi prefer\b", re.IGNORECASE),
    re.compile(r"\bi live in\b", re.IGNORECASE),
    re.compile(r"\bi(?:'m| am) based in\b", re.IGNORECASE),
)
_QUERY_PATTERNS = (
    re.compile(r"\bwhat do you remember\b", re.IGNORECASE),
    re.compile(r"\bwhat did i (?:tell|say to) you\b", re.IGNORECASE),
    re.compile(r"\bdo you (?:still )?remember\b", re.IGNORECASE),
    re.compile(r"\bmy (?:preferences|profile|memory)\b", re.IGNORECASE),
)
_PROJECT_TERMS = frozenset(
    {
        "project",
        "projects",
        "built",
        "build",
        "case study",
        "architecture",
        "system design",
        "shipped",
    }
)
_TECHNICAL_TERMS = frozenset(
    {
        "how does",
        "how do",
        "why",
        "explain",
        "difference",
        "trade-off",
        "tradeoff",
        "compare",
        "rag",
        "langgraph",
        "langchain",
        "python",
        "postgres",
        "pgvector",
        "embedding",
        "llm",
        "agent",
        "mcp",
        "database",
        "cache",
    }
)
_PORTFOLIO_TERMS = frozenset(
    {
        "experience",
        "resume",
        "skills",
        "skill",
        "about",
        "background",
        "work history",
        "contact",
        "hire",
        "who is",
        "who are",
        "career",
    }
)


@dataclass(frozen=True, slots=True)
class Classification:
    intent: Intent
    confidence: float


def _contains_any(text: str, terms: frozenset[str]) -> int:
    return sum(1 for term in terms if term in text)


class IntentClassifier:
    """Rule-based classifier with an explicit low-confidence fallback."""

    def classify(self, question: str) -> Classification:
        text = " ".join(question.split())[:_MAX_QUESTION_CHARS]
        lowered = text.casefold()
        if not lowered:
            return Classification(intent="unclear", confidence=0.0)

        if _DELETE_RE.search(lowered):
            if re.search(r"\b(purge|erase)\b", lowered):
                return Classification(intent="sensitive_operation", confidence=0.9)
            return Classification(intent="memory_delete", confidence=0.9)

        # Query patterns are checked before update patterns: "what do you remember
        # about me?" contains "remember <word>", which the broad update pattern
        # would otherwise misread as a new statement to store.
        if any(pattern.search(lowered) for pattern in _QUERY_PATTERNS):
            return Classification(intent="memory_query", confidence=0.85)

        if any(pattern.search(lowered) for pattern in _UPDATE_PATTERNS):
            return Classification(intent="memory_update", confidence=0.85)

        technical = _contains_any(lowered, _TECHNICAL_TERMS)
        project = _contains_any(lowered, _PROJECT_TERMS)
        portfolio = _contains_any(lowered, _PORTFOLIO_TERMS)

        if project and technical:
            return Classification(intent="project_explanation", confidence=0.8)
        if project:
            return Classification(intent="project_explanation", confidence=0.7)
        if technical:
            confidence = 0.75 if technical > 1 else 0.6
            return Classification(intent="technical_question", confidence=confidence)
        if portfolio:
            confidence = 0.75 if portfolio > 1 else 0.6
            return Classification(intent="portfolio_knowledge", confidence=confidence)

        return Classification(intent="unclear", confidence=0.3)


__all__ = ["Classification", "IntentClassifier"]
