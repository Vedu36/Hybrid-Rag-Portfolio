"""Compare two RAG evaluation reports and fail on aggregate regressions.

Usage:

    uv run python evals/compare_evals.py evals/baseline.json evals/current.json

Both a raw ``RagEvalReport`` and the ``{"report": ...}`` artifact envelope are
accepted. Metrics missing or null in either file are skipped, so a
retrieval-only run never claims a faithfulness regression.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

from portfolio_ai.rag.regression import compare_reports, load_report


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("baseline", type=Path)
    parser.add_argument("current", type=Path)
    parser.add_argument("--tolerance", type=float, default=0.01)
    args = parser.parse_args(argv)

    try:
        baseline = load_report(args.baseline)
        current = load_report(args.current)
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        print(f"Could not read evaluation reports: {exc}", file=sys.stderr)
        return 2

    result = compare_reports(baseline, current, tolerance=args.tolerance)
    print(json.dumps(result.as_dict(), indent=2))
    return 0 if result.passed else 1


if __name__ == "__main__":
    raise SystemExit(main())
