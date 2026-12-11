"""GitHub ingestion tests with a mocked transport."""

from __future__ import annotations

import httpx

from portfolio_ai.rag.github import GitHubClient


def _repo(name: str, **overrides: object) -> dict[str, object]:
    payload: dict[str, object] = {
        "name": name,
        "description": f"{name} description",
        "html_url": f"https://github.com/alice/{name}",
        "default_branch": "main",
        "language": "Python",
        "topics": ["rag"],
        "stargazers_count": 4,
        "pushed_at": "2026-01-01T00:00:00Z",
        "fork": False,
        "archived": False,
    }
    payload.update(overrides)
    return payload


def _client(handler: httpx.MockTransport) -> GitHubClient:
    return GitHubClient(transport=handler, timeout_seconds=5)


async def test_builds_repository_documents_from_metadata_readme_and_manifest() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/users/alice/repos":
            return httpx.Response(200, json=[_repo("alpha"), _repo("forked", fork=True)])
        if request.url.host == "raw.githubusercontent.com":
            if request.url.path.endswith("README.md"):
                return httpx.Response(200, text="# Alpha\n\nA retrieval augmented demo.")
            if request.url.path.endswith("pyproject.toml"):
                return httpx.Response(200, text="[project]\nname='alpha'")
            return httpx.Response(404)
        return httpx.Response(404)

    result = await _client(httpx.MockTransport(handler)).build_documents(
        "alice",
        max_repos=5,
        max_file_bytes=10_000,
    )
    assert not result.errors
    assert [document.external_id for document in result.documents] == ["github:alpha"]
    document = result.documents[0]
    assert document.uri == "https://github.com/alice/alpha"
    assert document.metadata["repo"] == "alpha"
    joined = "\n".join(chunk.content for chunk in document.chunks)
    assert "retrieval augmented demo" in joined
    assert "name='alpha'" in joined


async def test_one_repository_failure_does_not_abort_the_run() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        if request.url.path == "/users/alice/repos":
            return httpx.Response(200, json=[_repo("broken"), _repo("alpha")])
        if request.url.host == "raw.githubusercontent.com":
            if "/broken/" in request.url.path:
                return httpx.Response(500)
            return httpx.Response(404)
        return httpx.Response(404)

    result = await _client(httpx.MockTransport(handler)).build_documents("alice", max_repos=5)
    assert [document.external_id for document in result.documents] == ["github:alpha"]
    assert any("broken" in error for error in result.errors)


async def test_rate_limit_is_sanitized() -> None:
    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(
            403,
            headers={"x-ratelimit-reset": "1760000000"},
            json={"message": "rate limit"},
        )

    try:
        await _client(httpx.MockTransport(handler)).list_repositories("alice")
    except Exception as exc:  # GitHubError
        assert "rate limit" in str(exc).lower()
        assert "1760000000" in str(exc)
    else:
        raise AssertionError("Expected GitHubError")
