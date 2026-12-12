"""Read-only tools and an executor that enforces limits.

Agent nodes never touch the filesystem, Git, or the database directly. They call
typed tools that wrap existing services. Every tool is read-only by default; the
executor refuses anything not explicitly marked read-only, caps the number of
calls per turn, applies a timeout, and truncates output.
"""

from __future__ import annotations

import asyncio
import json
import re
import time
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from typing import Protocol, cast

from portfolio_ai.agent.state import ToolCallRecord, ToolResultRecord
from portfolio_ai.content import ContentStore
from portfolio_ai.rag.service import RagService, RagServiceError

_SLUG_RE = re.compile(r"^[a-z0-9][a-z0-9-]{0,63}$")
_MAX_QUERY_CHARS = 2_000


class ToolError(RuntimeError):
    """A sanitized tool failure."""


class ToolLimitError(ToolError):
    """The turn requested more tool calls than policy allows."""


class ToolDeniedError(ToolError):
    """A tool exists but is not allowed to run."""


@dataclass(frozen=True, slots=True)
class ToolSpec:
    name: str
    description: str
    read_only: bool = True


class Tool(Protocol):
    spec: ToolSpec

    async def run(self, args: Mapping[str, object]) -> str: ...


def _require_query(args: Mapping[str, object]) -> str:
    value = args.get("query")
    if not isinstance(value, str) or not value.strip():
        raise ToolError("The query argument must be a non-empty string.")
    query = " ".join(value.split())[:_MAX_QUERY_CHARS]
    if not query:
        raise ToolError("The query argument cannot be blank.")
    return query


def _optional_limit(args: Mapping[str, object], *, default: int, maximum: int = 20) -> int:
    value = args.get("limit", default)
    if isinstance(value, bool) or not isinstance(value, int):
        raise ToolError("The limit argument must be an integer.")
    return min(max(1, value), maximum)


class ContentCatalogTool:
    spec = ToolSpec(
        name="content_catalog",
        description="List the portfolio projects with slug, title, category, and featured flag.",
    )

    def __init__(self, content: ContentStore) -> None:
        self._content = content

    async def run(self, args: Mapping[str, object]) -> str:
        catalog = [
            {
                "slug": entry.slug,
                "title": entry.title,
                "category": entry.category,
                "featured": entry.featured,
            }
            for entry in self._content.catalog()
        ]
        return json.dumps(catalog, ensure_ascii=False)


class ProjectLookupTool:
    spec = ToolSpec(
        name="project_lookup",
        description="Look up one project by slug and return its summary, stack, and highlights.",
    )

    def __init__(self, content: ContentStore) -> None:
        self._content = content

    async def run(self, args: Mapping[str, object]) -> str:
        value = args.get("slug")
        if not isinstance(value, str) or not _SLUG_RE.fullmatch(value.strip()):
            raise ToolError("The slug argument must be a short lowercase identifier.")
        project = self._content.find_project(value.strip())
        if project is None:
            return ""
        return json.dumps(
            {
                "slug": project.slug,
                "title": project.title,
                "summary": project.summary,
                "role": project.role,
                "stack": project.stack,
                "highlights": [item.detail for item in project.highlights],
            },
            ensure_ascii=False,
        )


class RagSearchTool:
    spec = ToolSpec(
        name="rag_search",
        description="Hybrid search over the resume and GitHub knowledge base.",
    )

    def __init__(self, rag: RagService | None) -> None:
        self._rag = rag

    async def run(self, args: Mapping[str, object]) -> str:
        if self._rag is None or not self._rag.configured:
            raise RagServiceError("Hybrid RAG is not configured.")
        query = _require_query(args)
        limit = _optional_limit(args, default=5, maximum=10)
        result = await self._rag.search(query, limit=limit)
        hits = [
            {
                "title": hit.title,
                "source": hit.source_label,
                "uri": hit.uri,
                "kind": hit.kind,
                "content": hit.content[:1_200],
            }
            for hit in result.hits
        ]
        return json.dumps({"query": query, "hits": hits}, ensure_ascii=False)


class ToolExecutor:
    """Execute validated tool calls within policy limits.

    Transient failures (timeouts, provider outages, unexpected exceptions) are
    retried with bounded exponential backoff so a momentary glitch does not fail
    an entire turn. Permanent policy/validation failures (unknown tool,
    non-read-only tool, invalid arguments, ToolError) are never retried.
    """

    def __init__(
        self,
        tools: Mapping[str, Tool],
        *,
        max_calls: int = 4,
        timeout_seconds: float = 20.0,
        max_chars: int = 4_000,
        max_retries: int = 2,
        retry_base_delay: float = 0.5,
        max_retry_delay: float = 8.0,
    ) -> None:
        self._tools = dict(tools)
        self._max_calls = max(1, max_calls)
        self._timeout = timeout_seconds
        self._max_chars = max(200, max_chars)
        self._max_retries = max(0, max_retries)
        self._retry_base_delay = max(0.0, retry_base_delay)
        self._max_retry_delay = max(self._retry_base_delay, max_retry_delay)

    @property
    def names(self) -> list[str]:
        return sorted(self._tools)

    async def execute(self, calls: Sequence[ToolCallRecord]) -> list[ToolResultRecord]:
        if len(calls) > self._max_calls:
            accepted = calls[: self._max_calls]
            results = await self._execute_with_dedup(accepted)
            results.append(
                {
                    "name": "executor",
                    "ok": False,
                    "content": "",
                    "latency_ms": 0,
                    "error": f"tool_call_limit:{self._max_calls}",
                }
            )
            return results
        return await self._execute_with_dedup(calls)

    async def _execute_with_dedup(
        self, calls: Sequence[ToolCallRecord]
    ) -> list[ToolResultRecord]:
        """Execute calls, skipping repeated identical calls within the same turn.

        A repeated call to the same tool with identical arguments returns the
        cached result instead of re-running the tool, which prevents redundant
        provider or retrieval work within a single turn.
        """
        results: list[ToolResultRecord] = []
        seen: set[tuple[str, str]] = set()
        cache: dict[tuple[str, str], ToolResultRecord] = {}
        for call in calls:
            key = self._call_key(call)
            if key in cache:
                results.append(cache[key])
                continue
            result = await self._execute_one(call)
            seen.add(key)
            cache[key] = result
            results.append(result)
        return results

    @staticmethod
    def _call_key(call: ToolCallRecord) -> tuple[str, str]:
        name = str(call.get("name", ""))
        args = call.get("args")
        canonical = (
            json.dumps(args, sort_keys=True) if isinstance(args, dict) else json.dumps(args)
        )
        return (name, canonical)

    async def _execute_one(self, call: ToolCallRecord) -> ToolResultRecord:
        name = str(call.get("name", ""))
        args = call.get("args")
        if not isinstance(args, dict):
            return self._failure(name, 0.0, "invalid_arguments")
        tool = self._tools.get(name)
        if tool is None:
            return self._failure(name, 0.0, "unknown_tool")
        if not tool.spec.read_only:
            return self._failure(name, 0.0, "tool_not_read_only")

        max_attempts = 1 + self._max_retries
        last_error: str | None = None
        last_latency = 0

        for attempt in range(max_attempts):
            started = time.perf_counter()
            try:
                content = await asyncio.wait_for(tool.run(args), timeout=self._timeout)
                latency = round((time.perf_counter() - started) * 1000)
                return {
                    "name": name,
                    "ok": True,
                    "content": content[: self._max_chars],
                    "latency_ms": latency,
                    "error": None,
                }
            except TimeoutError:
                last_error = "tool_timeout"
                last_latency = round((time.perf_counter() - started) * 1000)
            except RagServiceError:
                last_error = "tool_unavailable"
                last_latency = round((time.perf_counter() - started) * 1000)
            except ToolError as exc:
                # Permanent policy/validation failure; never retry.
                return self._failure(name, started, str(exc))
            except Exception:
                last_error = "tool_failed"
                last_latency = round((time.perf_counter() - started) * 1000)

            # Last attempt: stop retrying and report the failure.
            if attempt + 1 >= max_attempts:
                break

            # Exponential backoff with a cap, so retries stay bounded.
            delay = self._retry_base_delay * (2**attempt)
            await asyncio.sleep(min(delay, self._max_retry_delay))

        return self._failure(name, last_latency, last_error or "tool_failed")

    def _failure(self, name: str, started: float, error: str) -> ToolResultRecord:
        return {
            "name": name,
            "ok": False,
            "content": "",
            "latency_ms": round((time.perf_counter() - started) * 1000),
            "error": error,
        }


def build_default_tools(
    content: ContentStore,
    rag: RagService | None,
) -> dict[str, Tool]:
    tools: dict[str, Tool] = {
        "content_catalog": ContentCatalogTool(content),
        "project_lookup": ProjectLookupTool(content),
        "rag_search": RagSearchTool(rag),
    }
    return tools


def calls_for_route(route: str, question: str) -> list[ToolCallRecord]:
    """Choose tools per specialist route; never exceeds the executor cap."""
    if route == "portfolio":
        return [
            {"name": "content_catalog", "args": {}},
            {"name": "rag_search", "args": {"query": question, "limit": 5}},
        ]
    if route == "project":
        slug = _project_slug(question)
        calls: list[ToolCallRecord] = []
        if slug:
            calls.append({"name": "project_lookup", "args": {"slug": slug}})
        calls.append({"name": "rag_search", "args": {"query": question, "limit": 5}})
        return calls
    if route == "technical":
        return [{"name": "rag_search", "args": {"query": question, "limit": 6}}]
    if route == "answer":
        return [{"name": "rag_search", "args": {"query": question, "limit": 5}}]
    return []


def _project_slug(question: str) -> str | None:
    tokens = cast(list[str], re.findall(r"[a-z0-9][a-z0-9-]{2,63}", question.casefold()))
    for token in tokens:
        if "-" in token or token in {"openmcp"}:
            return token
    return None


__all__ = [
    "ContentCatalogTool",
    "ProjectLookupTool",
    "RagSearchTool",
    "Tool",
    "ToolDeniedError",
    "ToolError",
    "ToolExecutor",
    "ToolLimitError",
    "ToolSpec",
    "build_default_tools",
    "calls_for_route",
]
