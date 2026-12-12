"""Pydantic contracts shared by the API, content, and retrieval modules."""

from __future__ import annotations

import re
from typing import Literal, Self

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator
from pydantic.alias_generators import to_camel

AiProvider = Literal["ollama", "openai", "groq"]
ChatRole = Literal["user", "assistant"]
ChunkKind = Literal["profile", "project", "experience", "skills", "principle"]
RagSourceType = Literal["resume", "github"]
RagRetrievalMode = Literal["hybrid", "lexical"]
RagRerankMode = Literal["llm", "rrf"]
IngestionStatus = Literal["running", "succeeded", "partial", "failed"]

_METADATA_KEY_RE = re.compile(r"^[a-z][a-z0-9_]{0,40}$")


def _default_sources() -> list[RagSourceType]:
    return ["resume", "github"]


_CONVERSATION_ID_RE = re.compile(r"^[A-Za-z0-9_-]{1,64}$")


class CamelModel(BaseModel):
    """Accept and emit camelCase JSON while keeping snake_case Python fields."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="ignore",
    )


class ChatMessage(CamelModel):
    role: ChatRole
    content: str = Field(min_length=1, max_length=4000)

    @field_validator("content")
    @classmethod
    def _require_content(cls, value: str) -> str:
        stripped = value.strip()
        if not stripped:
            raise ValueError("Message content cannot be blank.")
        return stripped


class ChatRequest(CamelModel):
    conversation_id: str | None = Field(default=None, max_length=64)
    messages: list[ChatMessage] = Field(min_length=1, max_length=20)

    @field_validator("conversation_id")
    @classmethod
    def _validate_conversation_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _CONVERSATION_ID_RE.fullmatch(value):
            raise ValueError("conversationId must use letters, numbers, hyphens, or underscores.")
        return value

    @field_validator("messages")
    @classmethod
    def _bound_total_length(cls, value: list[ChatMessage]) -> list[ChatMessage]:
        if sum(len(message.content) for message in value) > 16_000:
            raise ValueError("Conversation is too long.")
        return value


class DiagnosticsRequest(CamelModel):
    action: Literal["ai", "content", "all"] = "all"


class IngestRequest(CamelModel):
    source: Literal["file", "url"] = "file"


class ProviderStatus(CamelModel):
    configured: bool
    provider: AiProvider
    model: str
    host: str
    is_local: bool
    key_configured: bool
    content_loaded: bool
    retrieval_limit: int
    memory_conversations: int
    cache_entries: int


class ProbeResult(CamelModel):
    ok: bool
    latency_ms: int
    provider: AiProvider
    model: str
    model_available: bool | None
    host: str
    error: str | None = None


class ContentSummary(CamelModel):
    loaded: bool
    source: str
    version: int
    projects: int
    chunks: int
    experience: int
    skill_groups: int


class ProviderHealth(CamelModel):
    configured: bool
    provider: AiProvider
    model: str
    host: str
    is_local: bool
    key_configured: bool
    content_loaded: bool


class HealthResponse(CamelModel):
    ok: bool
    service: str
    environment: str
    content: ContentSummary
    provider: ProviderHealth
    timestamp: str


class ContentCatalogEntry(CamelModel):
    slug: str
    title: str
    category: str
    featured: bool


class ContentResponse(CamelModel):
    summary: ContentSummary
    catalog: list[ContentCatalogEntry]


class DiagnosticsResponse(CamelModel):
    ai: ProbeResult | None = None
    content: ContentSummary | None = None
    ran_at: str | None = None


class EvalCaseResult(CamelModel):
    question: str
    expected: str
    ranked: list[str]
    rank: int | None
    passed: bool


class RetrievalEvalReport(CamelModel):
    limit: int
    cases: list[EvalCaseResult]
    hit_at_1: float
    hit_at_k: float
    mrr: float


class ArchitectureStep(CamelModel):
    label: str
    title: str
    detail: str


class Decision(CamelModel):
    question: str
    choice: str
    tradeoff: str


class Highlight(CamelModel):
    title: str
    detail: str


class Project(CamelModel):
    slug: str
    title: str
    kicker: str
    summary: str
    description: str
    year: str
    category: str
    repo: str
    live_url: str | None = None
    featured: bool
    status: str
    role: str
    timeline: str
    problem: str
    approach: list[str]
    architecture: list[ArchitectureStep]
    decisions: list[Decision]
    highlights: list[Highlight]
    stack: list[str]
    accent: str
    motif: str


class Experience(CamelModel):
    company: str
    role: str
    period: str
    location: str
    summary: str
    responsibilities: list[str]
    stack: list[str]
    current: bool | None = None


class SkillGroup(CamelModel):
    title: str
    description: str
    items: list[str]
    signal: str


class Principle(CamelModel):
    number: str
    title: str
    body: str


class NavItem(CamelModel):
    href: str
    label: str


class Site(CamelModel):
    name: str
    short_name: str
    initials: str
    role: str
    company: str
    headline: str
    intro: str
    short_bio: str
    location: str
    timezone: str
    availability: str
    email: str | None = None
    url: str
    github_username: str
    github_url: str
    linkedin_url: str | None = None
    x_url: str | None = None
    resume_url: str | None = None
    site_description: str
    keywords: list[str]


class ContentSnapshot(CamelModel):
    version: int = 1
    source: str
    site: Site
    navigation: list[NavItem]
    focus_areas: list[str]
    projects: list[Project]
    experience: list[Experience]
    skill_groups: list[SkillGroup]
    principles: list[Principle]
    now_items: list[str]

    @model_validator(mode="after")
    def _unique_project_slugs(self) -> Self:
        slugs = [project.slug for project in self.projects]
        if len(set(slugs)) != len(slugs):
            raise ValueError("Project slugs must be unique.")
        if not self.projects:
            raise ValueError("The content snapshot must contain at least one project.")
        return self


# --- Hybrid RAG contracts -------------------------------------------------


class RagFilters(CamelModel):
    """Bounded metadata filters. Unknown keys are rejected."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )

    source_types: list[RagSourceType] | None = Field(default=None, max_length=2)
    kinds: list[str] | None = Field(default=None, max_length=10)
    metadata: dict[str, str] | None = Field(default=None, max_length=20)

    @field_validator("kinds")
    @classmethod
    def _validate_kinds(cls, value: list[str] | None) -> list[str] | None:
        if value is None:
            return None
        cleaned = sorted({kind.strip().lower() for kind in value if kind.strip()})
        if any(not re.fullmatch(r"[a-z][a-z0-9_-]{0,40}", kind) for kind in cleaned):
            raise ValueError("kinds entries must be short lowercase identifiers.")
        return cleaned or None

    @field_validator("metadata")
    @classmethod
    def _validate_metadata(cls, value: dict[str, str] | None) -> dict[str, str] | None:
        if value is None:
            return None
        cleaned: dict[str, str] = {}
        for key, item in value.items():
            if not _METADATA_KEY_RE.fullmatch(key):
                raise ValueError(f"Unsupported metadata filter key: {key!r}.")
            text = item.strip()
            if not text or len(text) > 120:
                raise ValueError(f"Metadata filter {key!r} must be 1-120 characters.")
            cleaned[key] = text
        return cleaned or None


class RagSearchRequest(CamelModel):
    query: str = Field(min_length=1, max_length=2000)
    limit: int = Field(default=8, ge=1, le=20)
    filters: RagFilters | None = None

    @field_validator("query")
    @classmethod
    def _require_query(cls, value: str) -> str:
        stripped = " ".join(value.split())
        if not stripped:
            raise ValueError("query cannot be blank.")
        return stripped


class RagCitation(CamelModel):
    index: int = Field(ge=1)
    chunk_id: str
    title: str
    document_title: str
    source_type: RagSourceType
    source_label: str
    uri: str | None = None
    snippet: str = Field(max_length=420)


class RagSearchHit(CamelModel):
    chunk_id: str
    document_id: str
    document_external_id: str
    title: str
    document_title: str
    source_type: RagSourceType
    source_label: str
    uri: str | None = None
    kind: str
    content: str
    metadata: dict[str, str]
    dense_score: float | None = None
    bm25_score: float | None = None
    rrf_score: float
    rerank_score: float | None = None


class RagSearchResponse(CamelModel):
    query: str
    rewritten_query: str
    retrieval_mode: RagRetrievalMode
    rerank_mode: RagRerankMode
    hits: list[RagSearchHit]
    citations: list[RagCitation]
    abstained: bool
    latency_ms: int


class RagRunSummary(CamelModel):
    run_id: str
    source_type: RagSourceType
    status: IngestionStatus
    started_at: str
    finished_at: str | None = None
    documents_seen: int
    documents_indexed: int
    documents_skipped: int
    chunks_indexed: int
    errors: list[str]


class RagSourceStatus(CamelModel):
    source_type: RagSourceType
    external_id: str
    label: str
    uri: str | None = None
    documents: int
    chunks: int
    last_ingested_at: str | None = None


class RagStatusResponse(CamelModel):
    configured: bool
    reachable: bool
    database_host: str | None = None
    embedding_provider: str
    embedding_model: str
    embedding_dimensions: int
    sources: list[RagSourceStatus]
    documents: int
    chunks: int
    last_runs: list[RagRunSummary]
    error: str | None = None


class RagIngestRequest(CamelModel):
    sources: list[RagSourceType] = Field(
        default_factory=_default_sources,
        min_length=1,
        max_length=2,
    )
    force: bool = False
    background: bool = True

    @field_validator("sources")
    @classmethod
    def _unique_sources(cls, value: list[RagSourceType]) -> list[RagSourceType]:
        return list(dict.fromkeys(value))


class RagIngestRunRef(CamelModel):
    run_id: str
    source_type: RagSourceType
    status: IngestionStatus


class RagIngestResponse(CamelModel):
    accepted: bool
    runs: list[RagIngestRunRef]


class RagEvalCaseResult(CamelModel):
    question: str
    expected_chunk_ids: list[str]
    retrieved_chunk_ids: list[str]
    recall_at_k: float
    reciprocal_rank: float
    citation_accuracy: float | None = None
    faithfulness: float | None = None
    error: str | None = None


class RagEvalReport(CamelModel):
    dataset: str
    dataset_version: str = "unversioned"
    k: int
    cases: list[RagEvalCaseResult]
    recall_at_k: float
    mrr: float
    citation_accuracy: float | None = None
    faithfulness: float | None = None
    faithfulness_method: str = "llm-judge"
    judged_cases: int = 0
    thresholds: dict[str, float] = Field(default_factory=dict)
    passed: bool | None = None
    failed_checks: list[str] = Field(default_factory=list)
    unchecked_checks: list[str] = Field(default_factory=list)


# --- Agent contracts ------------------------------------------------------


class StrictCamelModel(CamelModel):
    """Agent requests reject unknown fields so a client cannot smuggle identity."""

    model_config = ConfigDict(
        alias_generator=to_camel,
        populate_by_name=True,
        extra="forbid",
    )


class AgentSessionResponse(CamelModel):
    session_id: str
    kind: Literal["visitor"]
    expires_at: int


class AgentChatRequest(StrictCamelModel):
    conversation_id: str | None = Field(default=None, max_length=64)
    messages: list[ChatMessage] = Field(min_length=1, max_length=20)

    @field_validator("conversation_id")
    @classmethod
    def _validate_conversation_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _CONVERSATION_ID_RE.fullmatch(value):
            raise ValueError("conversationId must use letters, numbers, hyphens, or underscores.")
        return value

    @field_validator("messages")
    @classmethod
    def _bound_total_length(cls, value: list[ChatMessage]) -> list[ChatMessage]:
        if sum(len(message.content) for message in value) > 16_000:
            raise ValueError("Conversation is too long.")
        return value


class AgentResumeRequest(StrictCamelModel):
    approval_id: str = Field(min_length=8, max_length=64)
    approved: bool
    conversation_id: str | None = Field(default=None, max_length=64)


class AgentResumeResponse(CamelModel):
    status: Literal["completed", "denied", "pending"]
    answer: str
    replayed: bool = False


class AgentMemoryWriteRequest(StrictCamelModel):
    content: str = Field(min_length=1, max_length=2000)
    tier: Literal["semantic", "episodic"] = "semantic"
    kind: str = Field(default="fact", min_length=1, max_length=40)
    confidence: float = Field(default=0.6, ge=0.0, le=1.0)
    dedup_key: str | None = Field(default=None, max_length=80)

    @field_validator("content")
    @classmethod
    def _require_content(cls, value: str) -> str:
        stripped = " ".join(value.split())
        if not stripped:
            raise ValueError("Memory content cannot be blank.")
        return stripped

    @field_validator("kind")
    @classmethod
    def _validate_kind(cls, value: str) -> str:
        if not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", value):
            raise ValueError("kind must be a short lowercase identifier.")
        return value


class AgentMemoryUpdateRequest(StrictCamelModel):
    content: str | None = Field(default=None, min_length=1, max_length=2000)
    confidence: float | None = Field(default=None, ge=0.0, le=1.0)

    @model_validator(mode="after")
    def _require_change(self) -> Self:
        if self.content is None and self.confidence is None:
            raise ValueError("Provide content, confidence, or both.")
        return self


class AgentMemoryItem(CamelModel):
    id: str
    tier: Literal["semantic", "episodic"]
    kind: str
    content: str
    confidence: float
    status: str
    created_at: str
    updated_at: str


class AgentMemoryListResponse(CamelModel):
    items: list[AgentMemoryItem]
    count: int


# --- Feedback contracts ---------------------------------------------------

FeedbackReason = Literal["inaccurate", "slow", "unhelpful", "other"]

_TRACE_ID_RE = re.compile(r"^[0-9a-f]{32}$")


class FeedbackRequest(StrictCamelModel):
    rating: int = Field(ge=1, le=5)
    reason: FeedbackReason | None = None
    comment: str | None = Field(default=None, max_length=500)
    trace_id: str | None = Field(default=None, max_length=32)
    conversation_id: str | None = Field(default=None, max_length=64)

    @field_validator("comment")
    @classmethod
    def _normalize_comment(cls, value: str | None) -> str | None:
        if value is None:
            return None
        normalized = " ".join(value.split())
        return normalized or None

    @field_validator("trace_id")
    @classmethod
    def _validate_trace_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _TRACE_ID_RE.fullmatch(value):
            raise ValueError("traceId must be a 32-character lowercase hex id.")
        return value

    @field_validator("conversation_id")
    @classmethod
    def _validate_conversation_id(cls, value: str | None) -> str | None:
        if value is None:
            return None
        if not _CONVERSATION_ID_RE.fullmatch(value):
            raise ValueError("conversationId must use letters, numbers, hyphens, or underscores.")
        return value


class FeedbackResponse(CamelModel):
    id: str
    accepted: bool = True


class FeedbackRecent(CamelModel):
    id: str
    created_at: str
    rating: int
    helpful: bool
    reason: str | None = None
    comment: str | None = None
    trace_id: str | None = None


class FeedbackSummaryResponse(CamelModel):
    total: int
    average_rating: float | None = None
    helpful_rate: float | None = None
    comment_count: int = 0
    by_reason: dict[str, int] = Field(default_factory=dict)
    by_prompt_version: dict[str, int] = Field(default_factory=dict)
    recent: list[FeedbackRecent] = Field(default_factory=list)
