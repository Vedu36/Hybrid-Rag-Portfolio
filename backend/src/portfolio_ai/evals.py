"""Deterministic retrieval evaluations.

These cases are content invariants: each question should retrieve the project it
is about within the configured top-k. They run without a model provider, so they
can gate every deployment.
"""

from __future__ import annotations

from dataclasses import dataclass

from portfolio_ai.content import ContentStore
from portfolio_ai.retrieval import Retriever
from portfolio_ai.schemas import EvalCaseResult, RetrievalEvalReport


@dataclass(frozen=True, slots=True)
class EvalCase:
    question: str
    expected: str


EVAL_CASES: tuple[EvalCase, ...] = (
    EvalCase("How did the CRM SQL copilot work?", "crm-sql-copilot"),
    EvalCase("Which project uses agents with Wikipedia and ArXiv?", "research-agent"),
    EvalCase("Show the document RAG assistant", "document-rag-assistant"),
    EvalCase("What does the agentic MLOps pipeline do?", "agentic-mlops-pipeline"),
    EvalCase("Tell me about the OpenMCP tooling project", "openmcp"),
    EvalCase("How was the super resolution GAN trained?", "super-resolution-gan"),
)


def run_retrieval_evals(store: ContentStore, *, limit: int = 3) -> RetrievalEvalReport:
    retriever = Retriever(store.chunks)
    results: list[EvalCaseResult] = []
    reciprocal_ranks: list[float] = []

    for case in EVAL_CASES:
        ranked = [
            chunk.slug
            for chunk in retriever.projects(case.question, limit)
            if chunk.slug is not None
        ]
        rank = ranked.index(case.expected) + 1 if case.expected in ranked else None
        reciprocal_ranks.append(1.0 / rank if rank else 0.0)
        results.append(
            EvalCaseResult(
                question=case.question,
                expected=case.expected,
                ranked=ranked,
                rank=rank,
                passed=rank is not None,
            )
        )

    total = len(results)
    hit_at_1 = sum(1 for result in results if result.rank == 1) / total
    hit_at_k = sum(1 for result in results if result.passed) / total
    mrr = sum(reciprocal_ranks) / total

    return RetrievalEvalReport(
        limit=limit,
        cases=results,
        hit_at_1=round(hit_at_1, 4),
        hit_at_k=round(hit_at_k, 4),
        mrr=round(mrr, 4),
    )
