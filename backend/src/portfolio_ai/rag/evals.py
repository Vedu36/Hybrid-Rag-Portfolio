"""Retrieval and generation evaluation for the hybrid RAG pipeline.

Recall@K is measured at the document level: a hit counts when its document
external id belongs to the expected document set. This keeps ground truth stable
across chunk-id regeneration. Faithfulness is judge-based and is only reported
when a Groq judge is configured; citation accuracy is deterministic.
"""

from __future__ import annotations

import json
import logging
import math
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path

from portfolio_ai.llm import LlmGateway
from portfolio_ai.rag.citations import citation_accuracy
from portfolio_ai.rag.models import ChunkRecord
from portfolio_ai.rag.service import RagService
from portfolio_ai.schemas import RagEvalCaseResult, RagEvalReport

logger = logging.getLogger(__name__)

DEFAULT_EVAL_FILE = Path(__file__).resolve().parents[3] / "evals" / "rag_cases.json"

THRESHOLD_KEYS = ("recallAtK", "mrr", "citationAccuracy", "faithfulness")


class EvalDataError(RuntimeError):
    """The committed evaluation dataset is missing or malformed."""


@dataclass(frozen=True, slots=True)
class EvalCase:
    question: str
    expected_documents: tuple[str, ...]


@dataclass(frozen=True, slots=True)
class EvalDataset:
    name: str
    version: str
    thresholds: Mapping[str, float]
    cases: tuple[EvalCase, ...]


def _parse_thresholds(value: object) -> dict[str, float]:
    if value is None:
        return {}
    if not isinstance(value, dict):
        raise EvalDataError("Evaluation thresholds must be an object.")
    thresholds: dict[str, float] = {}
    for key, raw in value.items():
        if key not in THRESHOLD_KEYS:
            raise EvalDataError(f"Unknown evaluation threshold: {key}")
        if not isinstance(raw, (int, float)) or isinstance(raw, bool):
            raise EvalDataError(f"Threshold {key} must be numeric.")
        number = float(raw)
        if not math.isfinite(number) or not 0.0 <= number <= 1.0:
            raise EvalDataError(f"Threshold {key} must be between 0 and 1.")
        thresholds[key] = number
    return thresholds


def load_dataset(path: Path = DEFAULT_EVAL_FILE) -> EvalDataset:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvalDataError("The RAG evaluation dataset could not be read.") from exc
    if not isinstance(payload, dict):
        raise EvalDataError("The RAG evaluation dataset must be an object.")
    name = payload.get("name")
    version = payload.get("version", "unversioned")
    cases_raw = payload.get("cases")
    if not isinstance(name, str) or not isinstance(cases_raw, list):
        raise EvalDataError("The RAG evaluation dataset is missing name or cases.")
    if not isinstance(version, str) or not version.strip():
        raise EvalDataError("The RAG evaluation dataset version must be a string.")
    thresholds = _parse_thresholds(payload.get("thresholds"))
    cases: list[EvalCase] = []
    for entry in cases_raw:
        if not isinstance(entry, dict):
            continue
        question = entry.get("question")
        expected = entry.get("expectedDocuments")
        if not isinstance(question, str) or not question.strip():
            continue
        if not isinstance(expected, list) or not all(isinstance(item, str) for item in expected):
            continue
        cases.append(EvalCase(question=question.strip(), expected_documents=tuple(expected)))
    if not cases:
        raise EvalDataError("The RAG evaluation dataset contains no usable cases.")
    return EvalDataset(
        name=name,
        version=version.strip(),
        thresholds=thresholds,
        cases=tuple(cases),
    )


def load_cases(path: Path = DEFAULT_EVAL_FILE) -> tuple[str, tuple[EvalCase, ...]]:
    dataset = load_dataset(path)
    return dataset.name, dataset.cases


def _threshold_gate(
    *,
    recall_at_k: float,
    mrr: float,
    citation_accuracy: float | None,
    faithfulness: float | None,
    thresholds: Mapping[str, float],
) -> tuple[bool | None, list[str], list[str]]:
    """Return (passed, failed, unchecked) without inventing unmeasured scores."""

    measured = {
        "recallAtK": recall_at_k,
        "mrr": mrr,
        "citationAccuracy": citation_accuracy,
        "faithfulness": faithfulness,
    }
    failed: list[str] = []
    unchecked: list[str] = []
    evaluated = 0
    for key, threshold in thresholds.items():
        value = measured[key]
        if value is None:
            unchecked.append(key)
            continue
        evaluated += 1
        if value < threshold:
            failed.append(key)
    if evaluated == 0:
        return None, failed, unchecked
    return not failed, failed, unchecked


async def run_rag_evals(
    service: RagService,
    gateway: LlmGateway,
    *,
    k: int = 5,
    judge: bool = True,
    generate: bool = True,
    path: Path = DEFAULT_EVAL_FILE,
) -> RagEvalReport:
    dataset = load_dataset(path)
    cases = dataset.cases
    results: list[RagEvalCaseResult] = []
    recalls: list[float] = []
    reciprocal_ranks: list[float] = []
    citation_scores: list[float] = []
    faithfulness_scores: list[float] = []
    judged = 0

    for case in cases:
        hits: tuple[ChunkRecord, ...] = ()
        text: str | None = None
        abstained = False
        try:
            if generate:
                answer = await service.answer(case.question, gateway=gateway, limit=k)
                hits = answer.result.hits
                text = answer.text
                abstained = answer.abstained
            else:
                result = await service.search(case.question, limit=k)
                hits = result.hits
                abstained = result.abstained
        except Exception as exc:  # one failed case must not abort the run
            logger.info("RAG eval case failed: %s", type(exc).__name__)
            results.append(
                RagEvalCaseResult(
                    question=case.question,
                    expected_chunk_ids=list(case.expected_documents),
                    retrieved_chunk_ids=[],
                    recall_at_k=0.0,
                    reciprocal_rank=0.0,
                    citation_accuracy=None,
                    faithfulness=None,
                    error="Answer generation failed.",
                )
            )
            recalls.append(0.0)
            reciprocal_ranks.append(0.0)
            continue

        documents = [hit.document_external_id for hit in hits]
        relevant = set(case.expected_documents)
        found = [document for document in documents if document in relevant]
        recall = len(set(found)) / len(relevant)
        first_rank = next(
            (index for index, document in enumerate(documents, start=1) if document in relevant),
            None,
        )
        reciprocal = 1.0 / first_rank if first_rank else 0.0
        citation = citation_accuracy(text, hits) if text is not None else None

        faithfulness: float | None = None
        error: str | None = None
        if generate and judge and text is not None and service.judge.configured and not abstained:
            context = "\n\n".join(hit.content for hit in hits)
            try:
                faithful, _ = await service.judge.judge(context, text)
                faithfulness = 1.0 if faithful else 0.0
                faithfulness_scores.append(faithfulness)
                judged += 1
            except Exception:
                error = "Faithfulness judge failed."

        results.append(
            RagEvalCaseResult(
                question=case.question,
                expected_chunk_ids=list(case.expected_documents),
                retrieved_chunk_ids=documents,
                recall_at_k=round(recall, 4),
                reciprocal_rank=round(reciprocal, 4),
                citation_accuracy=citation,
                faithfulness=faithfulness,
                error=error,
            )
        )
        recalls.append(recall)
        reciprocal_ranks.append(reciprocal)
        if citation is not None:
            citation_scores.append(citation)

    total = len(results)
    if not generate:
        method = "retrieval-only"
    elif judged:
        method = "llm-judge (Groq)"
    else:
        method = "not run"
    recall_at_k = round(sum(recalls) / total, 4) if total else 0.0
    mrr = round(sum(reciprocal_ranks) / total, 4) if total else 0.0
    citation = round(sum(citation_scores) / len(citation_scores), 4) if citation_scores else None
    faithfulness = (
        round(sum(faithfulness_scores) / len(faithfulness_scores), 4)
        if faithfulness_scores
        else None
    )
    passed, failed, unchecked = _threshold_gate(
        recall_at_k=recall_at_k,
        mrr=mrr,
        citation_accuracy=citation,
        faithfulness=faithfulness,
        thresholds=dataset.thresholds,
    )
    return RagEvalReport(
        dataset=dataset.name,
        dataset_version=dataset.version,
        k=k,
        cases=results,
        recall_at_k=recall_at_k,
        mrr=mrr,
        citation_accuracy=citation,
        faithfulness=faithfulness,
        faithfulness_method=method,
        judged_cases=judged,
        thresholds=dict(dataset.thresholds),
        passed=passed,
        failed_checks=failed,
        unchecked_checks=unchecked,
    )


__all__ = [
    "DEFAULT_EVAL_FILE",
    "THRESHOLD_KEYS",
    "EvalDataError",
    "EvalDataset",
    "load_cases",
    "load_dataset",
    "run_rag_evals",
]
