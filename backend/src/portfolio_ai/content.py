"""Loading, validating, and indexing the portfolio content snapshot.

The snapshot is generated from ``portfolio/src/lib/site.ts``. That TypeScript
module remains the canonical source for the UI; this service consumes a
generated JSON artifact so the two deployables share content without a runtime
dependency on each other.
"""

from __future__ import annotations

import json
import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Self
from urllib.parse import urlparse

import httpx
from pydantic import ValidationError

from portfolio_ai.config import public_host
from portfolio_ai.schemas import (
    ChunkKind,
    ContentCatalogEntry,
    ContentSnapshot,
    ContentSummary,
    Project,
)

logger = logging.getLogger(__name__)


class ContentStoreError(RuntimeError):
    """Raised when the content snapshot cannot be loaded or validated."""


@dataclass(frozen=True, slots=True)
class Chunk:
    id: str
    kind: ChunkKind
    title: str
    text: str
    slug: str | None = None
    featured: bool = False


def _join(*parts: str | None) -> str:
    return "\n".join(part.strip() for part in parts if part and part.strip())


def _project_text(project: Project) -> str:
    decisions = "\n".join(
        f"- {decision.question} {decision.choice} (Trade-off: {decision.tradeoff})"
        for decision in project.decisions
    )
    highlights = "\n".join(
        f"- {highlight.title}: {highlight.detail}" for highlight in project.highlights
    )
    return _join(
        f"Project: {project.title} ({project.category}, {project.year})",
        f"Kicker: {project.kicker}",
        f"Repository: {project.repo}",
        f"Status: {project.status}",
        f"Role: {project.role}. Timeline: {project.timeline}.",
        f"Summary: {project.summary}",
        f"Description: {project.description}",
        f"Problem: {project.problem}",
        "Approach: " + " ".join(project.approach),
        "Stack: " + ", ".join(project.stack),
        "Decisions:\n" + decisions if decisions else None,
        "Highlights:\n" + highlights if highlights else None,
    )


def build_chunks(snapshot: ContentSnapshot) -> tuple[Chunk, ...]:
    site = snapshot.site
    profile = _join(
        f"Profile: {site.name}, {site.role} at {site.company}.",
        f"Location: {site.location}. Timezone: {site.timezone}.",
        f"Availability: {site.availability}.",
        f"Headline: {site.headline}",
        f"Intro: {site.intro}",
        f"Short bio: {site.short_bio}",
        "Focus areas: " + ", ".join(snapshot.focus_areas),
        "Current work: " + "; ".join(snapshot.now_items),
        "Principles: "
        + "; ".join(f"{principle.title} — {principle.body}" for principle in snapshot.principles),
        f"GitHub: {site.github_url}",
        f"Email: {site.email or 'Not published. Use GitHub.'}",
    )

    chunks: list[Chunk] = [Chunk(id="profile", kind="profile", title=site.name, text=profile)]

    for project in snapshot.projects:
        chunks.append(
            Chunk(
                id=f"project:{project.slug}",
                kind="project",
                title=project.title,
                text=_project_text(project),
                slug=project.slug,
                featured=project.featured,
            )
        )

    for index, role in enumerate(snapshot.experience):
        chunks.append(
            Chunk(
                id=f"experience:{index}",
                kind="experience",
                title=f"{role.role} at {role.company}",
                text=_join(
                    f"Experience: {role.role} at {role.company} ({role.period}, {role.location}).",
                    f"Summary: {role.summary}",
                    "Responsibilities: " + " ".join(role.responsibilities),
                    "Stack: " + ", ".join(role.stack),
                ),
            )
        )

    for index, group in enumerate(snapshot.skill_groups):
        chunks.append(
            Chunk(
                id=f"skills:{index}",
                kind="skills",
                title=group.title,
                text=_join(
                    f"Skills — {group.title}: {group.description}",
                    "Items: " + ", ".join(group.items),
                ),
            )
        )

    for index, principle in enumerate(snapshot.principles):
        chunks.append(
            Chunk(
                id=f"principle:{index}",
                kind="principle",
                title=principle.title,
                text=f"Principle {principle.number} — {principle.title}: {principle.body}",
            )
        )

    return tuple(chunks)


class ContentStore:
    """A validated content snapshot plus its retrieval chunks."""

    def __init__(self, snapshot: ContentSnapshot, source: str) -> None:
        self._snapshot = snapshot
        self._source = source
        self._chunks = build_chunks(snapshot)

    @classmethod
    def from_file(cls, path: Path) -> Self:
        if not path.is_file():
            raise ContentStoreError(
                f"Content snapshot not found at {path}. Run 'npm run content:export' in portfolio/."
            )
        try:
            payload = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as exc:
            raise ContentStoreError(f"Could not read the content snapshot at {path}.") from exc
        return cls._from_payload(payload, source=path.name)

    @classmethod
    async def from_url(
        cls,
        url: str,
        *,
        transport: httpx.AsyncBaseTransport | None = None,
        timeout_seconds: float = 10.0,
    ) -> Self:
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ContentStoreError("CONTENT_SOURCE_URL must be an absolute http(s) URL.")
        timeout = httpx.Timeout(timeout_seconds, connect=5.0)
        async with httpx.AsyncClient(timeout=timeout, transport=transport) as client:
            try:
                response = await client.get(url, headers={"Accept": "application/json"})
            except httpx.HTTPError as exc:
                raise ContentStoreError(
                    f"Could not fetch the content snapshot from {url}."
                ) from exc
        if response.status_code != 200:
            raise ContentStoreError(f"The content source returned HTTP {response.status_code}.")
        try:
            payload: object = response.json()
        except ValueError as exc:
            raise ContentStoreError("The content source did not return JSON.") from exc
        return cls._from_payload(payload, source=public_host(url))

    @classmethod
    def _from_payload(cls, payload: object, *, source: str) -> Self:
        try:
            snapshot = ContentSnapshot.model_validate(payload)
        except ValidationError as exc:
            raise ContentStoreError(
                f"The content snapshot failed validation ({exc.error_count()} errors)."
            ) from exc
        return cls(snapshot, source=source)

    @property
    def snapshot(self) -> ContentSnapshot:
        return self._snapshot

    @property
    def source(self) -> str:
        return self._source

    @property
    def chunks(self) -> tuple[Chunk, ...]:
        return self._chunks

    def summary(self) -> ContentSummary:
        return ContentSummary(
            loaded=True,
            source=self._source,
            version=self._snapshot.version,
            projects=len(self._snapshot.projects),
            chunks=len(self._chunks),
            experience=len(self._snapshot.experience),
            skill_groups=len(self._snapshot.skill_groups),
        )

    def catalog(self) -> list[ContentCatalogEntry]:
        return [
            ContentCatalogEntry(
                slug=project.slug,
                title=project.title,
                category=project.category,
                featured=project.featured,
            )
            for project in self._snapshot.projects
        ]

    def find_project(self, slug: str) -> Project | None:
        return next(
            (project for project in self._snapshot.projects if project.slug == slug),
            None,
        )
