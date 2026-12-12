"""Tool execution limits, read-only enforcement, and built-in tool behavior."""

from __future__ import annotations

import asyncio
import json

import pytest

from portfolio_ai.agent.state import ToolCallRecord
from portfolio_ai.agent.tools import (
    ContentCatalogTool,
    ProjectLookupTool,
    Tool,
    ToolError,
    ToolExecutor,
    ToolSpec,
    calls_for_route,
)
from portfolio_ai.content import ContentStore


class EchoTool:
    spec = ToolSpec(name="echo", description="Echo text.")

    async def run(self, args: object) -> str:
        assert isinstance(args, dict)
        return str(args.get("text", "")) * 1000


class SlowTool:
    spec = ToolSpec(name="slow", description="Sleep.")

    async def run(self, args: object) -> str:
        await asyncio.sleep(0.2)
        return "late"


class WriteTool:
    spec = ToolSpec(name="write", description="Writes.", read_only=False)

    async def run(self, args: object) -> str:
        return "wrote"


def _executor(**kwargs: object) -> ToolExecutor:
    tools: dict[str, Tool] = {"echo": EchoTool(), "slow": SlowTool(), "write": WriteTool()}
    defaults: dict[str, object] = {
        "max_calls": 3,
        "timeout_seconds": 0.05,
        "max_chars": 100,
    }
    defaults.update(kwargs)
    return ToolExecutor(tools, **defaults)  # type: ignore[arg-type]


async def test_unknown_and_non_read_only_tools_are_refused() -> None:
    executor = _executor()
    results = await executor.execute(
        [
            {"name": "missing", "args": {}},
            {"name": "write", "args": {}},
        ]
    )
    assert results[0]["error"] == "unknown_tool"
    assert results[1]["error"] == "tool_not_read_only"


async def test_invalid_arguments_are_rejected() -> None:
    executor = _executor()
    result = await executor.execute([{"name": "echo", "args": "not-a-dict"}])  # type: ignore[typeddict-item]
    assert result[0]["error"] == "invalid_arguments"


async def test_timeout_is_reported_not_raised() -> None:
    executor = _executor(timeout_seconds=0.01)
    result = await executor.execute([{"name": "slow", "args": {}}])
    assert result[0]["ok"] is False
    assert result[0]["error"] == "tool_timeout"


async def test_output_is_truncated() -> None:
    executor = _executor(timeout_seconds=1.0, max_chars=200)
    result = await executor.execute([{"name": "echo", "args": {"text": "abcdef"}}])
    assert result[0]["ok"] is True
    assert len(result[0]["content"]) == 200


async def test_output_limit_has_a_safety_floor() -> None:
    executor = _executor(timeout_seconds=1.0, max_chars=1)
    result = await executor.execute([{"name": "echo", "args": {"text": "abcdef"}}])
    assert len(result[0]["content"]) == 200


async def test_call_limit_is_enforced() -> None:
    executor = _executor(max_calls=1, timeout_seconds=1.0)
    calls: list[ToolCallRecord] = [
        {"name": "echo", "args": {"text": "a"}},
        {"name": "echo", "args": {"text": "b"}},
    ]
    results = await executor.execute(calls)
    assert len(results) == 2
    assert results[-1]["name"] == "executor"
    assert results[-1]["error"] == "tool_call_limit:1"


async def test_route_tool_selection_stays_read_only() -> None:
    assert [call["name"] for call in calls_for_route("portfolio", "about")] == [
        "content_catalog",
        "rag_search",
    ]
    assert [call["name"] for call in calls_for_route("technical", "rag")] == ["rag_search"]
    assert calls_for_route("memory", "what do you remember") == []
    assert calls_for_route("sensitive", "forget") == []


async def test_content_catalog_and_project_lookup(content: ContentStore) -> None:
    catalog = json.loads(await ContentCatalogTool(content).run({}))
    assert catalog
    slug = catalog[0]["slug"]
    project = json.loads(await ProjectLookupTool(content).run({"slug": slug}))
    assert project["slug"] == slug


async def test_project_lookup_rejects_unsafe_slug(content: ContentStore) -> None:
    with pytest.raises(ToolError):
        await ProjectLookupTool(content).run({"slug": "../../etc/passwd"})


class FlakyTool:
    """Fails a fixed number of times, then succeeds (transient failure)."""

    spec = ToolSpec(name="flaky", description="Fails then succeeds.")

    def __init__(self, fail_times: int = 1) -> None:
        self.fail_times = fail_times
        self.calls = 0

    async def run(self, args: object) -> str:
        self.calls += 1
        if self.calls <= self.fail_times:
            raise RuntimeError("transient glitch")
        return "ok"


class RejectTool:
    """Always raises a permanent ToolError (must not be retried)."""

    spec = ToolSpec(name="reject", description="Rejects.")

    def __init__(self) -> None:
        self.calls = 0

    async def run(self, args: object) -> str:
        self.calls += 1
        raise ToolError("policy violation")


def _retry_executor(tools: dict[str, Tool], **kwargs: object) -> ToolExecutor:
    defaults: dict[str, object] = {
        "max_calls": 3,
        "timeout_seconds": 1.0,
        "max_chars": 100,
        "max_retries": 2,
        "retry_base_delay": 0.01,
        "max_retry_delay": 1.0,
    }
    defaults.update(kwargs)
    return ToolExecutor(tools, **defaults)


async def test_transient_failure_is_retried_then_succeeds() -> None:
    flaky = FlakyTool(fail_times=2)
    executor = _retry_executor({"flaky": flaky}, max_retries=3)
    results = await executor.execute([{"name": "flaky", "args": {}}])
    assert results[0]["ok"] is True
    assert results[0]["content"] == "ok"
    # Initial attempt plus two retries.
    assert flaky.calls == 3


async def test_repeated_transient_failure_exhausts_retries() -> None:
    flaky = FlakyTool(fail_times=10)
    executor = _retry_executor({"flaky": flaky})
    results = await executor.execute([{"name": "flaky", "args": {}}])
    assert results[0]["ok"] is False
    assert results[0]["error"] == "tool_failed"
    # Initial attempt plus two retries, then bounded stop.
    assert flaky.calls == 3


async def test_permanent_tool_error_is_not_retried() -> None:
    reject = RejectTool()
    executor = _retry_executor({"reject": reject})
    results = await executor.execute([{"name": "reject", "args": {}}])
    assert results[0]["ok"] is False
    assert results[0]["error"] == "policy violation"
    # Permanent errors are never retried.
    assert reject.calls == 1


class CountingTool:
    """Counts how many times run is invoked."""

    spec = ToolSpec(name="count", description="Counts invocations.")

    def __init__(self) -> None:
        self.calls = 0

    async def run(self, args: object) -> str:
        self.calls += 1
        return str(self.calls)


async def test_repeated_identical_call_is_not_re_executed() -> None:
    counter = CountingTool()
    executor = _retry_executor({"count": counter})
    calls: list[ToolCallRecord] = [
        {"name": "count", "args": {"q": "a"}},
        {"name": "count", "args": {"q": "a"}},
        {"name": "count", "args": {"q": "a"}},
    ]
    results = await executor.execute(calls)
    assert len(results) == 3
    # Only the first call actually ran the tool; duplicates reuse the result.
    assert counter.calls == 1
    assert all(result["ok"] is True and result["content"] == "1" for result in results)


async def test_different_args_are_each_executed() -> None:
    counter = CountingTool()
    executor = _retry_executor({"count": counter})
    calls: list[ToolCallRecord] = [
        {"name": "count", "args": {"q": "a"}},
        {"name": "count", "args": {"q": "b"}},
    ]
    results = await executor.execute(calls)
    assert counter.calls == 2
    assert results[0]["content"] == "1"
    assert results[1]["content"] == "2"


async def test_repeated_call_under_limit_still_dedups() -> None:
    counter = CountingTool()
    executor = ToolExecutor(
        {"count": counter}, max_calls=5, max_retries=0, max_chars=100
    )
    calls: list[ToolCallRecord] = [
        {"name": "count", "args": {}},
        {"name": "count", "args": {}},
    ]
    results = await executor.execute(calls)
    assert counter.calls == 1
    assert len(results) == 2
