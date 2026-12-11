"""Groq helper tests with mocked HTTP responses."""

from __future__ import annotations

import json

import httpx

from portfolio_ai.config import Settings
from portfolio_ai.rag.assist import FaithfulnessJudge, GroqClient, ListwiseReranker, QueryRewriter
from portfolio_ai.rag.models import ChunkRecord


def _settings(key: str | None = "test-key") -> Settings:
    return Settings(_env_file=None, groq_api_key=key, groq_model="llama-3.3-70b-versatile")


def _response(content: dict[str, object]) -> httpx.Response:
    return httpx.Response(
        200,
        json={"choices": [{"message": {"content": json.dumps(content)}}]},
    )


def _chunk(identifier: str) -> ChunkRecord:
    return ChunkRecord(
        id=identifier,
        document_id=f"doc-{identifier}",
        document_external_id=f"github:{identifier}",
        title=identifier,
        document_title=identifier,
        source_type="github",
        source_label="GitHub",
        uri=None,
        kind="github_repo",
        content=f"{identifier} content",
        metadata={},
        token_count=2,
    )


async def test_rewrite_without_groq_returns_original() -> None:
    rewriter = QueryRewriter(GroqClient(_settings(None)))
    assert await rewriter.rewrite("and that project?", [("user", "Tell me about alpha")]) == (
        "and that project?"
    )


async def test_rewrite_uses_recent_history() -> None:
    seen: list[str] = []

    def handler(request: httpx.Request) -> httpx.Response:
        payload = json.loads(request.content)
        seen.extend(message["content"] for message in payload["messages"])
        return _response({"query": "alpha repository architecture"})

    client = GroqClient(_settings(), transport=httpx.MockTransport(handler))
    rewritten = await QueryRewriter(client).rewrite(
        "How does it work?",
        [("user", "Tell me about the alpha repository"), ("assistant", "Alpha uses MCP.")],
    )
    assert rewritten == "alpha repository architecture"
    assert any("alpha repository" in text for text in seen)


async def test_rerank_ordering_and_fallback() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _response({"ranking": [2, 1]})

    client = GroqClient(_settings(), transport=httpx.MockTransport(handler))
    reranked, mode = await ListwiseReranker(client).rerank("alpha", [_chunk("a"), _chunk("b")])
    assert mode == "llm"
    assert [item.id for item in reranked] == ["b", "a"]
    assert reranked[0].rerank_score is not None


async def test_rerank_invalid_ranking_falls_back() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _response({"ranking": [99, "x"]})

    client = GroqClient(_settings(), transport=httpx.MockTransport(handler))
    reranked, mode = await ListwiseReranker(client).rerank("alpha", [_chunk("a"), _chunk("b")])
    assert mode == "rrf"
    assert [item.id for item in reranked] == ["a", "b"]


async def test_faithfulness_judge() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return _response({"faithful": False, "unsupported": ["invented metric"]})

    judge = FaithfulnessJudge(GroqClient(_settings(), transport=httpx.MockTransport(handler)))
    faithful, unsupported = await judge.judge("context", "answer")
    assert faithful is False
    assert unsupported == ["invented metric"]
