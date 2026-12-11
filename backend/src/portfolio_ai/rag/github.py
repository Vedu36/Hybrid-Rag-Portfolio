"""GitHub repository ingestion: metadata, README, and dependency manifests.

Full source trees are intentionally not indexed. The knowledge source is the
public description of each repository plus the files that explain how it is
built. Raw file downloads go through raw.githubusercontent.com so repository
reads do not consume the REST API rate limit.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from urllib.parse import quote

import httpx

from portfolio_ai.gateway.cache import CacheRegistry
from portfolio_ai.rag.text import DocumentDraft, TextBlock, build_document, markdown_blocks

_USERNAME_RE = re.compile(r"^[A-Za-z0-9](?:[A-Za-z0-9-]{0,37}[A-Za-z0-9])?$")
_API_ROOT = "https://api.github.com"
_RAW_ROOT = "https://raw.githubusercontent.com"
_README_NAMES = ("README.md", "README.rst", "README.txt", "readme.md")
_MANIFEST_NAMES = (
    "pyproject.toml",
    "package.json",
    "requirements.txt",
    "Cargo.toml",
    "go.mod",
    "Dockerfile",
    "docker-compose.yml",
    "compose.yaml",
)


class GitHubError(RuntimeError):
    """A sanitized GitHub ingestion failure."""


@dataclass(frozen=True, slots=True)
class GitHubRepo:
    name: str
    description: str | None
    html_url: str
    default_branch: str
    language: str | None
    topics: tuple[str, ...]
    stars: int
    pushed_at: str | None
    fork: bool
    archived: bool


@dataclass(frozen=True, slots=True)
class GitHubIngestion:
    documents: tuple[DocumentDraft, ...]
    errors: tuple[str, ...] = ()
    warnings: tuple[str, ...] = field(default_factory=tuple)


class GitHubClient:
    def __init__(
        self,
        *,
        token: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_seconds: float = 20.0,
        cache: CacheRegistry | None = None,
        cache_ttl_seconds: int = 3600,
    ) -> None:
        self._token = token
        self._transport = transport
        self._timeout = timeout_seconds
        self._cache = cache
        self._cache_ttl = max(1, cache_ttl_seconds)

    def _headers(self, *, raw: bool = False) -> dict[str, str]:
        headers = {"Accept": "application/vnd.github+json", "User-Agent": "portfolio-ai-rag"}
        if not raw:
            headers["X-GitHub-Api-Version"] = "2022-11-28"
        if self._token:
            headers["Authorization"] = f"Bearer {self._token}"
        return headers

    def _client(self) -> httpx.AsyncClient:
        return httpx.AsyncClient(
            timeout=httpx.Timeout(self._timeout, connect=8.0),
            transport=self._transport,
            follow_redirects=True,
        )

    async def list_repositories(self, username: str) -> list[GitHubRepo]:
        username = username.strip()
        if not _USERNAME_RE.fullmatch(username):
            raise GitHubError("The configured GitHub username is not valid.")
        cache_key = self._cache.key("tool", "github-repos", username) if self._cache else None
        if cache_key and self._cache:
            cached = await self._cache.get_json("tool", cache_key)
            if cached is not None:
                cached_repos = _repos_from_payload(cached.get("repos"))
                if cached_repos:
                    return cached_repos

        url = f"{_API_ROOT}/users/{quote(username)}/repos"
        params = {"per_page": "100", "sort": "pushed", "direction": "desc", "type": "owner"}
        async with self._client() as client:
            try:
                response = await client.get(url, params=params, headers=self._headers())
            except httpx.HTTPError as exc:
                raise GitHubError("Could not reach the GitHub API.") from exc
        if response.status_code == 404:
            raise GitHubError("The configured GitHub user was not found.")
        if response.status_code in {403, 429}:
            reset = response.headers.get("x-ratelimit-reset", "later")
            raise GitHubError(
                "GitHub rate limit reached. Set GITHUB_TOKEN or retry after "
                f"the reset window ({reset})."
            )
        if response.status_code != 200:
            raise GitHubError(f"GitHub returned HTTP {response.status_code}.")
        try:
            payload = response.json()
        except ValueError as exc:
            raise GitHubError("GitHub returned malformed repository data.") from exc
        if not isinstance(payload, list):
            raise GitHubError("GitHub returned an unexpected repository payload.")
        repos: list[GitHubRepo] = []
        for entry in payload:
            if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
                continue
            name = entry["name"]
            html_url = entry.get("html_url")
            if not isinstance(html_url, str):
                html_url = f"https://github.com/{username}/{name}"
            default_branch = entry.get("default_branch")
            if not isinstance(default_branch, str):
                default_branch = "main"
            stars = entry.get("stargazers_count")
            if not isinstance(stars, int):
                stars = 0
            topics = entry.get("topics")
            repos.append(
                GitHubRepo(
                    name=name,
                    description=entry.get("description")
                    if isinstance(entry.get("description"), str)
                    else None,
                    html_url=html_url,
                    default_branch=default_branch,
                    language=entry.get("language")
                    if isinstance(entry.get("language"), str)
                    else None,
                    topics=tuple(item for item in topics if isinstance(item, str))
                    if isinstance(topics, list)
                    else (),
                    stars=stars,
                    pushed_at=entry.get("pushed_at")
                    if isinstance(entry.get("pushed_at"), str)
                    else None,
                    fork=bool(entry.get("fork")),
                    archived=bool(entry.get("archived")),
                )
            )
        if cache_key and self._cache and repos:
            await self._cache.set_json(
                cache_key,
                {"repos": [_repo_to_payload(repo) for repo in repos]},
                ttl_seconds=self._cache_ttl,
                dependencies=("github",),
            )
        return repos

    async def _fetch_raw(
        self,
        client: httpx.AsyncClient,
        owner: str,
        repo: str,
        branch: str,
        path: str,
        *,
        max_bytes: int,
    ) -> str | None:
        cache_key = (
            self._cache.key("tool", "github-raw", owner, repo, branch, path)
            if self._cache
            else None
        )
        if cache_key and self._cache:
            cached = await self._cache.get_json("tool", cache_key)
            if cached is not None:
                text = cached.get("text")
                return str(text) if isinstance(text, str) and text.strip() else None

        url = f"{_RAW_ROOT}/{quote(owner)}/{quote(repo)}/{quote(branch, safe='/')}/{path}"
        try:
            async with client.stream("GET", url, headers=self._headers(raw=True)) as response:
                if response.status_code == 404:
                    return None
                if response.status_code in {403, 429}:
                    raise GitHubError("Raw file downloads were rate limited.")
                if response.status_code != 200:
                    raise GitHubError(f"Raw file download returned HTTP {response.status_code}.")
                chunks: list[bytes] = []
                total = 0
                async for chunk in response.aiter_bytes():
                    total += len(chunk)
                    if total > max_bytes:
                        break
                    chunks.append(chunk)
        except httpx.HTTPError as exc:
            raise GitHubError("A raw file download failed.") from exc
        data = b"".join(chunks)
        text = data.decode("utf-8", "replace")
        cleaned = text.replace("\x00", "").strip() or None
        if cache_key and self._cache and cleaned is not None:
            await self._cache.set_json(
                cache_key,
                {"text": cleaned},
                ttl_seconds=self._cache_ttl,
                dependencies=("github", f"github:{repo}"),
            )
        return cleaned

    @staticmethod
    def _overview(repo: GitHubRepo) -> str:
        lines = [f"Repository: {repo.name}", f"URL: {repo.html_url}"]
        if repo.description:
            lines.append(f"Description: {repo.description}")
        if repo.language:
            lines.append(f"Primary language: {repo.language}")
        if repo.topics:
            lines.append(f"Topics: {', '.join(repo.topics)}")
        lines.append(f"Stars: {repo.stars}")
        if repo.pushed_at:
            lines.append(f"Last push: {repo.pushed_at}")
        return "\n".join(lines)

    async def _build_document(
        self,
        client: httpx.AsyncClient,
        username: str,
        repo: GitHubRepo,
        *,
        max_file_bytes: int,
        max_chars: int,
        overlap_chars: int,
        warnings: list[str],
    ) -> DocumentDraft | None:
        blocks = [TextBlock(text=self._overview(repo), heading="Overview")]
        readme_name = None
        readme_text = None
        for candidate in _README_NAMES:
            readme_text = await self._fetch_raw(
                client,
                username,
                repo.name,
                repo.default_branch,
                candidate,
                max_bytes=min(max_file_bytes, 120_000),
            )
            if readme_text:
                readme_name = candidate
                break
        if readme_text:
            blocks.extend(markdown_blocks(readme_text))
        else:
            warnings.append(f"{repo.name}: no README found.")

        manifests = 0
        for manifest in _MANIFEST_NAMES:
            if manifests >= 4:
                break
            text = await self._fetch_raw(
                client,
                username,
                repo.name,
                repo.default_branch,
                manifest,
                max_bytes=min(max_file_bytes, 40_000),
            )
            if text is None:
                continue
            manifests += 1
            blocks.append(TextBlock(text=text[:40_000], heading=f"Manifest: {manifest}"))

        document = build_document(
            external_id=f"github:{repo.name}",
            title=repo.name,
            uri=repo.html_url,
            blocks=blocks,
            kind="github_repo",
            metadata={
                "repo": repo.name,
                "language": repo.language or "",
                "archived": "true" if repo.archived else "false",
                "readme": readme_name or "",
            },
            max_chars=max_chars,
            overlap_chars=overlap_chars,
        )
        if document is None:
            warnings.append(f"{repo.name}: no indexable text.")
        return document

    async def build_documents(
        self,
        username: str,
        *,
        max_repos: int = 12,
        max_file_bytes: int = 256_000,
        max_chars: int = 1200,
        overlap_chars: int = 150,
    ) -> GitHubIngestion:
        repos = await self.list_repositories(username)
        selected = [repo for repo in repos if not repo.fork and not repo.archived][:max_repos]
        documents: list[DocumentDraft] = []
        errors: list[str] = []
        warnings: list[str] = []

        async with self._client() as client:
            for repo in selected:
                try:
                    document = await self._build_document(
                        client,
                        username,
                        repo,
                        max_file_bytes=max_file_bytes,
                        max_chars=max_chars,
                        overlap_chars=overlap_chars,
                        warnings=warnings,
                    )
                    if document is not None:
                        documents.append(document)
                except GitHubError as exc:
                    errors.append(f"{repo.name}: {exc}")
                except Exception:  # isolate a bad repository from the whole run
                    errors.append(f"{repo.name}: unexpected ingestion failure.")
        return GitHubIngestion(
            documents=tuple(documents), errors=tuple(errors), warnings=tuple(warnings)
        )

    async def build_repository_documents(
        self,
        username: str,
        repo_name: str,
        *,
        max_file_bytes: int = 256_000,
        max_chars: int = 1200,
        overlap_chars: int = 150,
    ) -> GitHubIngestion:
        """Build documents for a single repository. Used by webhook reindexing."""
        repos = await self.list_repositories(username)
        wanted = repo_name.strip().lower()
        repo = next((item for item in repos if item.name.lower() == wanted), None)
        if repo is None:
            raise GitHubError("The repository was not found for the configured user.")
        warnings: list[str] = []
        async with self._client() as client:
            try:
                document = await self._build_document(
                    client,
                    username,
                    repo,
                    max_file_bytes=max_file_bytes,
                    max_chars=max_chars,
                    overlap_chars=overlap_chars,
                    warnings=warnings,
                )
            except GitHubError as exc:
                return GitHubIngestion(documents=(), errors=(f"{repo.name}: {exc}",))
        documents = (document,) if document is not None else ()
        return GitHubIngestion(documents=documents, warnings=tuple(warnings))


def _repo_to_payload(repo: GitHubRepo) -> dict[str, object]:
    return {
        "name": repo.name,
        "description": repo.description,
        "htmlUrl": repo.html_url,
        "defaultBranch": repo.default_branch,
        "language": repo.language,
        "topics": list(repo.topics),
        "stars": repo.stars,
        "pushedAt": repo.pushed_at,
        "fork": repo.fork,
        "archived": repo.archived,
    }


def _repos_from_payload(payload: object) -> list[GitHubRepo]:
    if not isinstance(payload, list):
        return []
    repos: list[GitHubRepo] = []
    for entry in payload:
        if not isinstance(entry, dict) or not isinstance(entry.get("name"), str):
            continue
        topics = entry.get("topics")
        repos.append(
            GitHubRepo(
                name=str(entry["name"]),
                description=str(entry["description"]) if entry.get("description") else None,
                html_url=str(entry.get("htmlUrl", "")),
                default_branch=str(entry.get("defaultBranch", "main")),
                language=str(entry["language"]) if entry.get("language") else None,
                topics=tuple(str(item) for item in topics) if isinstance(topics, list) else (),
                stars=int(entry.get("stars", 0)) if isinstance(entry.get("stars"), int) else 0,
                pushed_at=str(entry["pushedAt"]) if entry.get("pushedAt") else None,
                fork=bool(entry.get("fork")),
                archived=bool(entry.get("archived")),
            )
        )
    return repos


__all__ = ["GitHubClient", "GitHubError", "GitHubIngestion", "GitHubRepo"]
