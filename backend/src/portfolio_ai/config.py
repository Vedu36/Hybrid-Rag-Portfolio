"""Environment-backed configuration for the portfolio AI service."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Literal
from urllib.parse import ParseResult, urlparse

from pydantic import Field, ValidationInfo, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict

DEFAULT_CONTENT_FILE = Path(__file__).resolve().parents[2] / "content" / "portfolio.json"

_LOCAL_HOST_RE = re.compile(r"^(localhost|127\.0\.0\.1|0\.0\.0\.0|::1)$")


def _safe_netloc(parsed: ParseResult) -> str:
    """Rebuild host and port without userinfo or query details."""
    hostname = parsed.hostname
    if not hostname:
        return ""
    host = f"[{hostname}]" if ":" in hostname and not hostname.startswith("[") else hostname
    try:
        port = parsed.port
    except ValueError:
        port = None
    return f"{host}:{port}" if port else host


class Settings(BaseSettings):
    """Settings are read from the environment and an optional backend/.env file."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        case_sensitive=False,
        extra="ignore",
    )

    app_name: str = "portfolio-ai"
    environment: str = "local"
    log_level: str = "INFO"

    ai_provider: Literal["ollama", "openai", "groq"] = "ollama"
    ai_base_url: str | None = None
    ai_model: str | None = None
    ai_api_key: str | None = None
    ai_temperature: float = 0.35
    ai_max_tokens: int = 700
    request_timeout_seconds: float = Field(default=45.0, gt=0)

    # Hybrid RAG. The pipeline is only active when SUPABASE_DB_URL is set;
    # otherwise chat keeps using the in-process lexical retriever.
    rag_enabled: bool = True
    supabase_db_url: str | None = None
    rag_pool_min_size: int = Field(default=1, ge=1, le=10)
    rag_pool_max_size: int = Field(default=4, ge=1, le=20)

    embedding_provider: Literal["fastembed"] = "fastembed"
    embedding_model: str = "BAAI/bge-small-en-v1.5"
    embedding_dimensions: int = Field(default=384, ge=64, le=4096)
    embedding_cache_dir: Path | None = None

    rag_resume_path: Path | None = None
    rag_github_username: str | None = None
    rag_github_token: str | None = None
    rag_github_max_repos: int = Field(default=12, ge=1, le=50)
    rag_github_max_file_bytes: int = Field(default=256_000, ge=1_000, le=2_000_000)
    rag_github_timeout_seconds: float = Field(default=20.0, gt=0, le=120)

    rag_chunk_max_chars: int = Field(default=1200, ge=300, le=4000)
    rag_chunk_overlap_chars: int = Field(default=150, ge=0, le=1000)
    rag_dense_candidates: int = Field(default=24, ge=1, le=200)
    rag_lexical_candidates: int = Field(default=24, ge=1, le=200)
    rag_rrf_k: int = Field(default=60, ge=1, le=1000)
    rag_rerank_candidates: int = Field(default=12, ge=1, le=50)
    rag_context_chunks: int = Field(default=5, ge=1, le=20)
    rag_context_max_chars: int = Field(default=6000, ge=500, le=30_000)
    rag_bm25_k1: float = Field(default=1.2, gt=0, le=5)
    rag_bm25_b: float = Field(default=0.75, ge=0, le=1)
    rag_dense_min_score: float = Field(default=0.22, ge=-1, le=1)
    rag_bm25_min_score: float = Field(default=1.0, ge=0, le=100)
    rag_query_rewrite: bool = True
    rag_llm_rerank: bool = True

    # --- Caching and gateway -------------------------------------------------
    cache_backend: Literal["auto", "upstash", "memory"] = "auto"
    cache_key_prefix: str = "portfolio-rag:v1"
    upstash_redis_rest_url: str | None = None
    upstash_redis_rest_token: str | None = None
    cache_exact_ttl_seconds: int = Field(default=900, ge=1, le=86_400)
    cache_semantic_ttl_seconds: int = Field(default=1800, ge=1, le=86_400)
    cache_embedding_ttl_seconds: int = Field(default=86_400, ge=60, le=604_800)
    cache_retrieval_ttl_seconds: int = Field(default=300, ge=1, le=86_400)
    cache_tool_ttl_seconds: int = Field(default=3600, ge=1, le=86_400)
    cache_semantic_threshold: float = Field(default=0.93, ge=0.5, le=1.0)
    cache_semantic_max_entries: int = Field(default=200, ge=1, le=5000)
    cache_lock_ttl_seconds: float = Field(default=30.0, gt=0, le=300)
    cache_lock_wait_seconds: float = Field(default=20.0, gt=0, le=120)

    gateway_fast_model: str = "openai/gpt-oss-20b"
    gateway_strong_model: str = "openai/gpt-oss-120b"
    gateway_helper_model: str = "openai/gpt-oss-20b"
    gateway_complexity_threshold: int = Field(default=3, ge=1, le=20)
    gateway_request_max_tokens: int = Field(default=900, ge=64, le=8000)
    gateway_context_token_budget: int = Field(default=5000, ge=256, le=30_000)
    gateway_history_token_budget: int = Field(default=1200, ge=0, le=10_000)
    gateway_daily_token_budget: int = Field(default=250_000, ge=0, le=50_000_000)
    gateway_max_retries: int = Field(default=2, ge=0, le=5)
    gateway_backoff_base_seconds: float = Field(default=0.25, gt=0, le=10)
    gateway_backoff_max_seconds: float = Field(default=4.0, gt=0, le=60)
    gateway_circuit_failure_threshold: int = Field(default=4, ge=1, le=50)
    gateway_circuit_cooldown_seconds: float = Field(default=30.0, gt=0, le=600)
    gateway_request_timeout_seconds: float = Field(default=45.0, gt=0, le=300)
    # Optional published rates. When unset, only token/call savings are reported.
    groq_price_input_per_million: float | None = Field(default=None, ge=0)
    groq_price_output_per_million: float | None = Field(default=None, ge=0)

    # --- Agent orchestration (LangGraph) ------------------------------------
    # Agents are opt-in: they stay disabled until a strong session secret exists.
    # Checkpoints persist workflow state only; durable memory shares SUPABASE_DB_URL.
    agent_enabled: bool = True
    agent_session_secret: str | None = None
    agent_session_ttl_seconds: int = Field(default=86_400, ge=300, le=2_592_000)
    agent_cookie_secure: bool = False
    agent_checkpoint_backend: Literal["sqlite", "postgres"] = "sqlite"
    agent_checkpoint_path: Path = Path(".agent_state/checkpoints.sqlite")
    agent_checkpoint_dsn: str | None = None
    agent_memory_enabled: bool = True
    agent_memory_top_k: int = Field(default=6, ge=1, le=20)
    agent_memory_min_score: float = Field(default=0.2, ge=-1, le=1)
    agent_max_tool_calls: int = Field(default=4, ge=1, le=20)
    agent_tool_timeout_seconds: float = Field(default=20.0, gt=0, le=120)
    agent_tool_max_chars: int = Field(default=4000, ge=200, le=20_000)
    agent_context_token_budget: int = Field(default=3500, ge=256, le=30_000)
    agent_max_graph_steps: int = Field(default=12, ge=1, le=50)

    # --- GitHub webhooks and reconciliation ---------------------------------
    github_webhook_secret: str | None = None
    github_webhook_max_bytes: int = Field(default=1_000_000, ge=1_000, le=10_000_000)
    rag_reconcile_interval_seconds: int = Field(default=3600, ge=0, le=604_800)

    groq_api_key: str | None = None
    groq_base_url: str = "https://api.groq.com/openai/v1"
    groq_model: str = "openai/gpt-oss-120b"
    groq_timeout_seconds: float = Field(default=20.0, gt=0, le=120)

    service_token: str | None = None
    cors_origins: str = "http://localhost:3000"

    # --- Operations console, tracing, and optional Langfuse export ----------
    # Traces are bounded and in process. Langfuse is optional and never on the
    # request path; local development works with no Langfuse deployment.
    ops_enabled: bool = True
    ops_trace_capacity: int = Field(default=200, ge=10, le=5000)
    ops_trace_max_events: int = Field(default=200, ge=10, le=1000)
    ops_sse_queue_size: int = Field(default=256, ge=16, le=10_000)
    ops_stream_heartbeat_seconds: float = Field(default=15.0, ge=1, le=60)
    langfuse_host: str | None = None
    langfuse_public_key: str | None = None
    langfuse_secret_key: str | None = None
    langfuse_flush_seconds: float = Field(default=2.0, ge=0.5, le=30)
    langfuse_batch_size: int = Field(default=20, ge=1, le=100)

    content_file: Path = DEFAULT_CONTENT_FILE
    content_source_url: str | None = None
    # Selects an append-only prompt variant; the value is stored in traces and
    # chat metadata so an answer can be tied to the rules that produced it.
    prompt_version: str = Field(default="v1", pattern=r"^[a-z0-9][a-z0-9._-]{0,31}$")

    # Visitor feedback is accepted through the service-token-protected proxy.
    # Postgres retains it when configured; otherwise it is a bounded local buffer.
    feedback_enabled: bool = True
    feedback_max_entries: int = Field(default=1000, ge=10, le=50_000)

    retrieval_limit: int = Field(default=3, ge=1, le=10)
    cache_ttl_seconds: int = Field(default=300, ge=1, le=86_400)
    cache_max_entries: int = Field(default=256, ge=1, le=10_000)
    max_conversations: int = Field(default=500, ge=1, le=10_000)
    conversation_ttl_seconds: int = Field(default=1800, ge=60, le=86_400)
    max_conversation_messages: int = Field(default=24, ge=4, le=100)

    max_messages: int = Field(default=20, ge=1, le=100)
    max_message_chars: int = Field(default=4000, ge=1, le=20_000)

    @field_validator("ai_temperature")
    @classmethod
    def _clamp_temperature(cls, value: float) -> float:
        return min(1.0, max(0.0, value))

    @field_validator("ai_max_tokens")
    @classmethod
    def _clamp_max_tokens(cls, value: int) -> int:
        return min(2000, max(1, value))

    @field_validator(
        "ai_base_url",
        "ai_model",
        "ai_api_key",
        "service_token",
        "content_source_url",
        "supabase_db_url",
        "embedding_cache_dir",
        "rag_resume_path",
        "rag_github_username",
        "rag_github_token",
        "groq_api_key",
        "upstash_redis_rest_url",
        "upstash_redis_rest_token",
        "github_webhook_secret",
        "agent_session_secret",
        "agent_checkpoint_dsn",
        "langfuse_host",
        "langfuse_public_key",
        "langfuse_secret_key",
        mode="before",
    )
    @classmethod
    def _blank_to_none(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            return stripped or None
        return value

    @field_validator("cors_origins", "environment", "log_level", mode="before")
    @classmethod
    def _strip_text(cls, value: object) -> object:
        if isinstance(value, str):
            stripped = value.strip()
            if stripped:
                return stripped
        return value

    @field_validator("agent_cookie_secure", mode="after")
    @classmethod
    def _default_cookie_secure(cls, value: bool, info: ValidationInfo) -> bool:
        """Secure cookies are required in non-local environments so the browser
        only sends the session cookie over HTTPS. Local development keeps False
        so the dev site on http://localhost:3000 works without TLS."""
        environment = info.data.get("environment", "local")
        if not value and environment != "local":
            return True
        return value

    @property
    def base_url(self) -> str:
        if self.ai_provider == "openai":
            default = "https://api.openai.com/v1"
        elif self.ai_provider == "groq":
            default = "https://api.groq.com/openai/v1"
        else:
            default = "http://127.0.0.1:11434"
        return (self.ai_base_url or default).rstrip("/")

    @property
    def model(self) -> str:
        default = {
            "openai": "gpt-4.1-mini",
            "groq": self.gateway_strong_model,
            "ollama": "llama3.2",
        }[self.ai_provider]
        return self.ai_model or default

    @property
    def cache_configured(self) -> bool:
        return self.cache_backend == "memory" or bool(
            self.upstash_redis_rest_url and self.upstash_redis_rest_token
        )

    @property
    def rag_configured(self) -> bool:
        return self.rag_enabled and bool(self.supabase_db_url)

    @property
    def agent_configured(self) -> bool:
        """Agents need an explicit strong secret; absence keeps them disabled."""
        return self.agent_enabled and bool(
            self.agent_session_secret and len(self.agent_session_secret) >= 32
        )

    @property
    def agent_memory_configured(self) -> bool:
        """Durable memory shares the RAG database and embedding model."""
        return self.agent_configured and self.agent_memory_enabled and self.rag_configured

    @property
    def groq_configured(self) -> bool:
        return bool(self.groq_api_key)

    @property
    def langfuse_configured(self) -> bool:
        """Langfuse export requires an explicit host and both keys."""
        return bool(self.langfuse_host and self.langfuse_public_key and self.langfuse_secret_key)

    @property
    def groq_chat_url(self) -> str:
        base = self.groq_base_url.rstrip("/")
        if base.endswith("/v1"):
            return f"{base}/chat/completions"
        return f"{base}/v1/chat/completions"

    @property
    def cors_origin_list(self) -> list[str]:
        return [
            origin.strip().rstrip("/") for origin in self.cors_origins.split(",") if origin.strip()
        ]

    @property
    def provider_is_local(self) -> bool:
        try:
            host = urlparse(self.base_url).hostname or ""
        except ValueError:
            return False
        return bool(_LOCAL_HOST_RE.match(host))

    def public_provider_host(self) -> str:
        """Return the provider endpoint without credentials or query parameters."""
        try:
            parsed = urlparse(self.base_url)
        except ValueError:
            return "configured endpoint"
        netloc = _safe_netloc(parsed)
        if not parsed.scheme or not netloc:
            return "configured endpoint"
        return f"{parsed.scheme}://{netloc}{parsed.path}".rstrip("/")


def public_host(url: str) -> str:
    """Reduce a URL to a safe display label."""
    try:
        parsed = urlparse(url)
    except ValueError:
        return "configured endpoint"
    netloc = _safe_netloc(parsed)
    if not parsed.scheme or not netloc:
        return "configured endpoint"
    return f"{parsed.scheme}://{netloc}{parsed.path}".rstrip("/")
