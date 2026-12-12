"""Evaluation dataset versioning, thresholds, and regression comparison."""

from __future__ import annotations

import json
from pathlib import Path

import pytest

from portfolio_ai.rag.evals import EvalDataError, load_dataset
from portfolio_ai.rag.regression import compare_reports, load_report

RAG_CASES = Path(__file__).resolve().parents[1] / "evals" / "rag_cases.json"


def test_committed_dataset_is_versioned_with_thresholds() -> None:
    dataset = load_dataset(RAG_CASES)
    assert dataset.name == "github-portfolio-v1"
    assert dataset.version == "1.0.0"
    assert dataset.cases
    assert set(dataset.thresholds) == {"recallAtK", "mrr", "citationAccuracy"}
    assert all(0.0 <= value <= 1.0 for value in dataset.thresholds.values())


def test_unknown_threshold_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "cases.json"
    path.write_text(
        json.dumps(
            {
                "name": "bad",
                "thresholds": {"vibes": 0.9},
                "cases": [{"question": "q", "expectedDocuments": ["doc"]}],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(EvalDataError, match="Unknown evaluation threshold"):
        load_dataset(path)


def test_out_of_range_threshold_is_rejected(tmp_path: Path) -> None:
    path = tmp_path / "cases.json"
    path.write_text(
        json.dumps(
            {
                "name": "bad",
                "thresholds": {"mrr": 1.5},
                "cases": [{"question": "q", "expectedDocuments": ["doc"]}],
            }
        ),
        encoding="utf-8",
    )
    with pytest.raises(EvalDataError, match="between 0 and 1"):
        load_dataset(path)


def test_regression_comparison_flags_only_measured_drops() -> None:
    baseline = {
        "recallAtK": 0.9,
        "mrr": 0.7,
        "citationAccuracy": 0.95,
        "faithfulness": None,
    }
    current = {
        "recallAtK": 0.8,
        "mrr": 0.72,
        "citationAccuracy": 0.95,
        "faithfulness": None,
    }
    result = compare_reports(baseline, current, tolerance=0.01)
    assert result.passed is False
    assert result.regressions == ("recallAtK",)
    assert result.improvements == ("mrr",)
    assert all(item.metric != "faithfulness" for item in result.metrics)


def test_regression_within_tolerance_passes() -> None:
    result = compare_reports(
        {"recallAtK": 0.9, "mrr": 0.7},
        {"recallAtK": 0.895, "mrr": 0.705},
        tolerance=0.01,
    )
    assert result.passed is True
    assert result.regressions == ()


def test_report_envelope_is_unwrapped(tmp_path: Path) -> None:
    path = tmp_path / "artifact.json"
    path.write_text(
        json.dumps({"report": {"recallAtK": 0.5, "mrr": 0.5}}),
        encoding="utf-8",
    )
    assert load_report(path) == {"recallAtK": 0.5, "mrr": 0.5}
