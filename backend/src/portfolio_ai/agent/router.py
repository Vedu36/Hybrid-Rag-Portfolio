"""Map classified intents to a single specialist route."""

from __future__ import annotations

from portfolio_ai.agent.state import Intent, Route

INTENT_ROUTES: dict[Intent, Route] = {
    "portfolio_knowledge": "portfolio",
    "project_explanation": "project",
    "technical_question": "technical",
    "memory_query": "memory",
    "memory_update": "memory",
    "memory_delete": "sensitive",
    "sensitive_operation": "sensitive",
    "unclear": "answer",
}

SPECIALIST_LABELS: dict[Route, str] = {
    "portfolio": "portfolio specialist",
    "project": "project specialist",
    "technical": "technical specialist",
    "memory": "memory specialist",
    "sensitive": "confirmation specialist",
    "answer": "general assistant",
}


class RouteResolver:
    """Pure intent-to-route mapping, shared by nodes and tests."""

    def resolve(self, intent: Intent) -> Route:
        return INTENT_ROUTES.get(intent, "answer")

    def label(self, route: Route) -> str:
        return SPECIALIST_LABELS.get(route, "general assistant")


__all__ = ["INTENT_ROUTES", "SPECIALIST_LABELS", "RouteResolver"]
