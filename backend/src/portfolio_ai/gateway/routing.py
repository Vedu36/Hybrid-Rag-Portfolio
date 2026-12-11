"""Query-complexity routing and per-task model selection."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Literal

from portfolio_ai.config import Settings

ComplexityTier = Literal["fast", "strong"]

_COMPLEX_MARKERS = (
    "compare",
    "versus",
    " vs ",
    "trade-off",
    "tradeoff",
    "why",
    "how would",
    "design",
    "architecture",
    "architect",
    "step by step",
    "in detail",
    "evaluate",
    "analyze",
    "analyse",
    "pros and cons",
    "implications",
    "optimize",
    "optimise",
    "debug",
    "root cause",
)
_MULTI_PART_RE = re.compile(
    r"\b(and|also|plus|then|after that|both|first|second|finally)\b", re.IGNORECASE
)
_CODE_RE = re.compile(r"[(){}\[\];=<>]|```|\bdef\b|\bclass\b|\bselect\b", re.IGNORECASE)


@dataclass(frozen=True, slots=True)
class ComplexityAssessment:
    tier: ComplexityTier
    score: int
    reasons: tuple[str, ...]


def classify_complexity(
    question: str,
    *,
    history_messages: int = 0,
    threshold: int = 3,
) -> ComplexityAssessment:
    """Heuristic, deterministic complexity classification.

    The classifier must be cheap and explainable. It is a routing hint, not a
    quality gate: a misclassification changes cost, not correctness.
    """
    text = " ".join(question.split())
    lowered = text.lower()
    score = 0
    reasons: list[str] = []

    words = len(text.split())
    if words > 12:
        score += 1
        reasons.append("long query")
    if words > 32:
        score += 1
        reasons.append("very long query")
    if words > 64:
        score += 1
        reasons.append("multi-sentence query")

    markers = sum(1 for marker in _COMPLEX_MARKERS if marker in lowered)
    if markers:
        score += min(2, markers)
        reasons.append(f"complex markers={markers}")

    if _MULTI_PART_RE.search(lowered) and text.count("?") + text.count(" and ") >= 2:
        score += 1
        reasons.append("multi-part question")

    if history_messages >= 4:
        score += 1
        reasons.append("long conversation")
    if text.count("?") > 1:
        score += 1
        reasons.append("multiple questions")
    if _CODE_RE.search(text):
        score += 1
        reasons.append("code or SQL present")
    if re.search(r"\b(which|what|who)\b.*\b(repository|repo|project)\b", lowered):
        score -= 1
        reasons.append("simple lookup")

    score = max(0, score)
    tier: ComplexityTier = "strong" if score >= threshold else "fast"
    return ComplexityAssessment(tier=tier, score=score, reasons=tuple(reasons))


@dataclass(frozen=True, slots=True)
class ModelRoute:
    task: str
    complexity: ComplexityTier
    primary_model: str
    fallback_models: tuple[str, ...]
    reason: str


class ModelRouter:
    """Maps a task and complexity to a primary model and fallback chain.

    Groq is the intended routing target. Other providers are single-model
    deployments, so routing collapses to the configured model.
    """

    HELPER_TASKS = frozenset({"rewrite", "rerank", "judge", "compress"})

    def __init__(self, settings: Settings) -> None:
        self._settings = settings
        self._routable = settings.ai_provider == "groq"
        self._fast = settings.gateway_fast_model
        self._strong = settings.gateway_strong_model
        self._helper = settings.gateway_helper_model
        self._configured = settings.model

    def route(
        self,
        task: str,
        assessment: ComplexityAssessment | None = None,
    ) -> ModelRoute:
        if not self._routable:
            return ModelRoute(
                task=task,
                complexity=assessment.tier if assessment else "fast",
                primary_model=self._configured,
                fallback_models=(),
                reason="single-model provider",
            )

        if task in self.HELPER_TASKS:
            primary = self._helper
            fallbacks = tuple(
                model for model in dict.fromkeys((self._fast, self._strong)) if model != primary
            )
            return ModelRoute(
                task=task,
                complexity="fast",
                primary_model=primary,
                fallback_models=fallbacks,
                reason="helper-task model",
            )

        tier = assessment.tier if assessment else "fast"
        primary = self._strong if tier == "strong" else self._fast
        other = self._fast if tier == "strong" else self._strong
        configured = self._configured
        fallbacks = tuple(model for model in dict.fromkeys((other, configured)) if model != primary)
        return ModelRoute(
            task=task,
            complexity=tier,
            primary_model=primary,
            fallback_models=fallbacks,
            reason=f"complexity={tier} score={assessment.score if assessment else 0}",
        )

    def snapshot(self) -> dict[str, object]:
        return {
            "routable": self._routable,
            "fastModel": self._fast,
            "strongModel": self._strong,
            "helperModel": self._helper,
            "configuredModel": self._configured,
            "threshold": self._settings.gateway_complexity_threshold,
        }


__all__ = [
    "ComplexityAssessment",
    "ComplexityTier",
    "ModelRoute",
    "ModelRouter",
    "classify_complexity",
]
