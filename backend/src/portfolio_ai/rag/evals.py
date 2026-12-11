"""Retrieval and generation evaluation for the hybrid RAG pipeline.

Recall@K is measured at the document level: a hit counts when its document
external id belongs to the expected document set. This keeps ground truth stable
across chunk-id regeneration. Faithfulness is judge-based and is only reported
when a Groq judge is configured; citation accuracy is deterministic.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path

from portfolio_ai.llm import LlmGateway
from portfolio_ai.rag.citations import citation_accuracy
from portfolio_ai.rag.models import ChunkRecord
from portfolio_ai.rag.service import RagService
from portfolio_ai.schemas import RagEvalCaseResult, RagEvalReport

logger = logging.getLogger(__name__)

DEFAULT_EVAL_FILE = Path(__file__).resolve().parents[3] / "evals" / "rag_cases.json"


class EvalDataError(RuntimeError):
    """The committed evaluation dataset is missing or malformed."""


@dataclass(frozen=True, slots=True)
class EvalCase:
    question: str
    expected_documents: tuple[str, ...]


def load_cases(path: Path = DEFAULT_EVAL_FILE) -> tuple[str, tuple[EvalCase, ...]]:
    try:
        payload = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError) as exc:
        raise EvalDataError("The RAG evaluation dataset could not be read.") from exc
    if not isinstance(payload, dict):
        raise EvalDataError("The RAG evaluation dataset must be an object.")
    name = payload.get("name")
    cases_raw = payload.get("cases")
    if not isinstance(name, str) or not isinstance(cases_raw, list):
        raise EvalDataError("The RAG evaluation dataset is missing name or cases.")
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
    return name, tuple(cases)


async def run_rag_evals(
    service: RagService,
    gateway: LlmGateway,
    *,
    k: int = 5,
    judge: bool = True,
    generate: bool = True,
    path: Path = DEFAULT_EVAL_FILE,
) -> RagEvalReport:
    name, cases = load_cases(path)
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
    return RagEvalReport(
        dataset=name,
        k=k,
        cases=results,
        recall_at_k=round(sum(recalls) / total, 4) if total else 0.0,
        mrr=round(sum(reciprocal_ranks) / total, 4) if total else 0.0,
        citation_accuracy=(
            round(sum(citation_scores) / len(citation_scores), 4) if citation_scores else None
        ),
        faithfulness=(
            round(sum(faithfulness_scores) / len(faithfulness_scores), 4)
            if faithfulness_scores
            else None
        ),
        faithfulness_method=method,
        judged_cases=judged,
    )


__all__ = ["DEFAULT_EVAL_FILE", "EvalDataError", "load_cases", "run_rag_evals"]
