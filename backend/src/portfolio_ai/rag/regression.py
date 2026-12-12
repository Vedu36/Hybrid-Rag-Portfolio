"""Compare evaluation reports and flag regressions.

The comparison is intentionally conservative: a metric that is absent or null in
either report is skipped rather than treated as zero. Only measured values are
compared, so a missing judge or a retrieval-only run never invents a score.
"""

from __future__ import annotations

import json
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from typing import Any

METRICS: tuple[tuple[str, str], ...] = (
    ("recallAtK", "recall_at_k"),
    ("mrr", "mrr"),
    ("citationAccuracy", "citation_accuracy"),
    ("faithfulness", "faithfulness"),
)


@dataclass(frozen=True, slots=True)
class MetricComparison:
    metric: str
    baseline: float
    current: float

    @property
    def delta(self) -> float:
        return round(self.current - self.baseline, 4)


@dataclass(frozen=True, slots=True)
class RegressionResult:
    metrics: tuple[MetricComparison, ...]
    regressions: tuple[str, ...]
    improvements: tuple[str, ...]
    passed: bool
    tolerance: float

    def as_dict(self) -> dict[str, Any]:
        return {
            "passed": self.passed,
            "tolerance": self.tolerance,
            "metrics": [
                {
                    "metric": item.metric,
                    "baseline": item.baseline,
                    "current": item.current,
                    "delta": item.delta,
                    "regressed": item.metric in self.regressions,
                }
                for item in self.metrics
            ],
            "regressions": list(self.regressions),
            "improvements": list(self.improvements),
        }


def _number(value: object) -> float | None:
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return round(float(value), 4)


def _metric(report: Mapping[str, Any], *keys: str) -> float | None:
    for key in keys:
        if key in report:
            return _number(report[key])
    return None


def compare_reports(
    baseline: Mapping[str, Any],
    current: Mapping[str, Any],
    *,
    tolerance: float = 0.01,
) -> RegressionResult:
    """Compare aggregate metrics from two ``RagEvalReport`` payloads.

    A metric regresses when it drops by more than ``tolerance``. Improvements use
    the same tolerance so small noise is not reported as a result.
    """

    if tolerance < 0:
        raise ValueError("tolerance must be non-negative.")

    comparisons: list[MetricComparison] = []
    regressions: list[str] = []
    improvements: list[str] = []
    for camel, snake in METRICS:
        left = _metric(baseline, camel, snake)
        right = _metric(current, camel, snake)
        if left is None or right is None:
            continue
        comparison = MetricComparison(metric=camel, baseline=left, current=right)
        comparisons.append(comparison)
        if comparison.delta < -tolerance:
            regressions.append(camel)
        elif comparison.delta > tolerance:
            improvements.append(camel)

    return RegressionResult(
        metrics=tuple(comparisons),
        regressions=tuple(regressions),
        improvements=tuple(improvements),
        passed=not regressions,
        tolerance=tolerance,
    )


def load_report(path: Path) -> Mapping[str, Any]:
    """Read either a raw report or an artifact with a ``report`` envelope."""

    payload = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(payload, dict):
        raise ValueError("The evaluation report must be a JSON object.")
    nested = payload.get("report")
    if isinstance(nested, dict):
        return nested
    return payload


__all__ = [
    "METRICS",
    "MetricComparison",
    "RegressionResult",
    "compare_reports",
    "load_report",
]
