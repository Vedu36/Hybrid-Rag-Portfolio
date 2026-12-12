"""FastAPI application factory and lifespan wiring."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from typing import Any

import httpx
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from portfolio_ai.agent.checkpoints import (
    AgentCheckpointError,
    CheckpointConfig,
    open_checkpointer,
)
from portfolio_ai.agent.classifier import IntentClassifier
from portfolio_ai.agent.context import ContextWindowManager
from portfolio_ai.agent.graph import build_agent_graph
from portfolio_ai.agent.memory import MemoryManager, MemoryStore
from portfolio_ai.agent.nodes import AgentRuntime
from portfolio_ai.agent.repository import InMemoryMemoryStore, PostgresMemoryStore
from portfolio_ai.agent.router import RouteResolver
from portfolio_ai.agent.session import SessionSigner
from portfolio_ai.agent.tools import ToolExecutor, build_default_tools
from portfolio_ai.api import agent as agent_api
from portfolio_ai.api import chat as chat_api
from portfolio_ai.api import feedback as feedback_api
from portfolio_ai.api import gateway as gateway_api
from portfolio_ai.api import live as live_api
from portfolio_ai.api import ops as ops_api
from portfolio_ai.api import rag as rag_api
from portfolio_ai.api import webhooks as webhooks_api
from portfolio_ai.cache import TTLCache
from portfolio_ai.config import Settings
from portfolio_ai.content import ContentStore
from portfolio_ai.feedback import (
    FeedbackStore,
    InMemoryFeedbackStore,
    PostgresFeedbackStore,
)
from portfolio_ai.gateway.cache import build_cache_registry
from portfolio_ai.gateway.resilience import CircuitBreakerRegistry
from portfolio_ai.gateway.routing import ModelRouter
from portfolio_ai.gateway.usage import PriceRates, UsageLedger
from portfolio_ai.llm import LlmGateway
from portfolio_ai.memory import ConversationStore
from portfolio_ai.observability import LangfuseExporter, TraceMiddleware, TraceStore
from portfolio_ai.orchestrator import AssistantOrchestrator
from portfolio_ai.prompt import resolve_prompt_rules
from portfolio_ai.rag.embeddings import EmbeddingProvider, build_embedding_provider
from portfolio_ai.rag.prompt import resolve_rag_rules
from portfolio_ai.rag.service import RagService, RagServiceError
from portfolio_ai.retrieval import RetrievedChunk

logger = logging.getLogger(__name__)


def create_app(
    settings: Settings | None = None,
    *,
    transport: httpx.AsyncBaseTransport | None = None,
) -> FastAPI:
    resolved = settings or Settings()
    # Fail fast: an unknown prompt variant would otherwise surface only when a
    # visitor sends a message.
    resolve_prompt_rules(resolved.prompt_version)
    resolve_rag_rules(resolved.prompt_version)
    ops_store = (
        TraceStore(
            capacity=resolved.ops_trace_capacity,
            max_events_per_trace=resolved.ops_trace_max_events,
            subscriber_queue_size=resolved.ops_sse_queue_size,
        )
        if resolved.ops_enabled
        else None
    )
    langfuse_exporter: LangfuseExporter | None = None
    langfuse_host = resolved.langfuse_host
    langfuse_public_key = resolved.langfuse_public_key
    langfuse_secret_key = resolved.langfuse_secret_key
    if ops_store is not None and langfuse_host and langfuse_public_key and langfuse_secret_key:
        langfuse_exporter = LangfuseExporter(
            host=langfuse_host,
            public_key=langfuse_public_key,
            secret_key=langfuse_secret_key,
            transport=transport,
            batch_size=resolved.langfuse_batch_size,
            flush_seconds=resolved.langfuse_flush_seconds,
        )

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        stack = AsyncExitStack()
        await stack.__aenter__()
        content = ContentStore.from_file(resolved.content_file)
        cache: TTLCache[list[RetrievedChunk]] = TTLCache(
            ttl_seconds=resolved.cache_ttl_seconds,
            max_entries=resolved.cache_max_entries,
        )
        memory = ConversationStore(
            max_conversations=resolved.max_conversations,
            ttl_seconds=resolved.conversation_ttl_seconds,
            max_messages=resolved.max_conversation_messages,
        )
        cache_registry = build_cache_registry(
            prefix=resolved.cache_key_prefix,
            backend=resolved.cache_backend,
            upstash_url=resolved.upstash_redis_rest_url,
            upstash_token=resolved.upstash_redis_rest_token,
            lock_ttl_seconds=resolved.cache_lock_ttl_seconds,
            transport=transport,
        )
        usage = UsageLedger(daily_token_budget=resolved.gateway_daily_token_budget)
        router = ModelRouter(resolved)
        breakers = CircuitBreakerRegistry()
        gateway = LlmGateway(
            resolved,
            transport=transport,
            cache=cache_registry,
            usage=usage,
            router=router,
            breakers=breakers,
        )
        rag: RagService | None = None
        if resolved.rag_configured:
            try:
                rag = RagService.from_settings(
                    resolved,
                    github_username=content.snapshot.site.github_username,
                    transport=transport,
                    cache=cache_registry,
                    usage=usage,
                )
                rag.open()
            except (RagServiceError, ValueError) as exc:
                logger.warning("Hybrid RAG is unavailable at startup: %s", exc)
                rag = None

        orchestrator = AssistantOrchestrator(
            content=content,
            cache=cache,
            memory=memory,
            gateway=gateway,
            settings=resolved,
            rag=rag,
        )

        feedback_store: FeedbackStore | None = None
        if resolved.feedback_enabled:
            if rag is not None:
                feedback_store = PostgresFeedbackStore(rag.repository.pool)
            else:
                feedback_store = InMemoryFeedbackStore(max_entries=resolved.feedback_max_entries)

        agent_runtime: AgentRuntime | None = None
        agent_graph: Any = None
        agent_signer: SessionSigner | None = None
        agent_memory: MemoryManager | None = None
        if resolved.agent_configured and resolved.agent_session_secret is not None:
            agent_signer = SessionSigner(
                resolved.agent_session_secret,
                ttl_seconds=resolved.agent_session_ttl_seconds,
            )
            memory_store: MemoryStore | None = None
            embeddings: EmbeddingProvider | None = None
            if resolved.agent_memory_configured and rag is not None:
                memory_store = PostgresMemoryStore(rag.repository.pool)
                embeddings = rag.embeddings
            elif resolved.agent_memory_enabled:
                # Local development fallback: durable memory without Postgres.
                # Data is lost on restart; production should use Postgres.
                memory_store = InMemoryMemoryStore()
                embeddings = build_embedding_provider(
                    provider=resolved.embedding_provider,
                    model=resolved.embedding_model,
                    dimensions=resolved.embedding_dimensions,
                    cache_dir=resolved.embedding_cache_dir,
                )
            if memory_store is not None and embeddings is not None:
                agent_memory = MemoryManager(
                    memory_store,
                    embeddings,
                    top_k=resolved.agent_memory_top_k,
                    min_score=resolved.agent_memory_min_score,
                )
            runtime = AgentRuntime(
                settings=resolved,
                content=content,
                gateway=gateway,
                memory=agent_memory,
                executor=ToolExecutor(
                    build_default_tools(content, rag),
                    max_calls=resolved.agent_max_tool_calls,
                    timeout_seconds=resolved.agent_tool_timeout_seconds,
                    max_chars=resolved.agent_tool_max_chars,
                ),
                context=ContextWindowManager(
                    token_budget=resolved.agent_context_token_budget,
                    tool_max_chars=resolved.agent_tool_max_chars,
                ),
                classifier=IntentClassifier(),
                resolver=RouteResolver(),
            )
            # Production: when Supabase is configured, use Postgres checkpoints
            # so agent state survives restarts and works across replicas.
            # Local development without SUPABASE_DB_URL stays on SQLite.
            checkpoint_backend = resolved.agent_checkpoint_backend
            if resolved.supabase_db_url and checkpoint_backend == "sqlite":
                checkpoint_backend = "postgres"
            checkpoint = CheckpointConfig(
                backend=checkpoint_backend,
                sqlite_path=resolved.agent_checkpoint_path,
                postgres_dsn=resolved.agent_checkpoint_dsn or resolved.supabase_db_url,
            )
            try:
                checkpointer = await stack.enter_async_context(open_checkpointer(checkpoint))
                agent_graph = build_agent_graph(runtime, checkpointer)
                agent_runtime = runtime
            except AgentCheckpointError as exc:
                logger.warning("Agent checkpoints unavailable; agents disabled: %s", exc)

        app.state.settings = resolved
        app.state.content = content
        app.state.cache = cache
        app.state.memory = memory
        app.state.gateway = gateway
        app.state.gateway_router = router
        app.state.gateway_breakers = breakers
        app.state.usage = usage
        app.state.price_rates = PriceRates(
            input_per_million=resolved.groq_price_input_per_million,
            output_per_million=resolved.groq_price_output_per_million,
        )
        app.state.cache_registry = cache_registry
        app.state.orchestrator = orchestrator
        app.state.rag = rag
        app.state.feedback = feedback_store
        app.state.agent_runtime = agent_runtime
        app.state.agent_graph = agent_graph
        app.state.agent_signer = agent_signer
        app.state.agent_memory = agent_memory
        app.state.webhook_secret = resolved.github_webhook_secret
        app.state.ops = ops_store
        app.state.langfuse_exporter = langfuse_exporter

        reconcile_task: asyncio.Task[None] | None = None
        if rag is not None and resolved.rag_reconcile_interval_seconds > 0:
            reconcile_task = asyncio.create_task(
                _reconcile_loop(rag, resolved.rag_reconcile_interval_seconds)
            )

        langfuse_task: asyncio.Task[None] | None = None
        langfuse_stop = asyncio.Event()
        if ops_store is not None and langfuse_exporter is not None:
            langfuse_task = asyncio.create_task(
                langfuse_exporter.run(ops_store.subscribe(), stop=langfuse_stop)
            )

        logger.info(
            "portfolio-ai ready: provider=%s model=%s content=%s projects=%d chunks=%d "
            "rag=%s cache=%s reconcile=%s ops=%s langfuse=%s feedback=%s",
            resolved.ai_provider,
            resolved.model,
            content.source,
            len(content.snapshot.projects),
            len(content.chunks),
            "configured" if rag else "lexical-fallback",
            cache_registry.backend.name,
            "on" if reconcile_task else "off",
            "on" if ops_store else "off",
            "on" if langfuse_task else "off",
            "postgres"
            if isinstance(feedback_store, PostgresFeedbackStore)
            else "memory"
            if feedback_store is not None
            else "off",
        )
        try:
            yield
        finally:
            if langfuse_task is not None:
                langfuse_stop.set()
                try:
                    await asyncio.wait_for(langfuse_task, timeout=10)
                except TimeoutError:
                    langfuse_task.cancel()
                    with suppress(asyncio.CancelledError):
                        await langfuse_task
            if reconcile_task is not None:
                reconcile_task.cancel()
                with suppress(asyncio.CancelledError):
                    await reconcile_task
            if rag is not None:
                await rag.aclose()
            await stack.aclose()
            await cache_registry.aclose()

    app = FastAPI(
        title="Portfolio AI",
        version="0.1.0",
        description="Retrieval, LLM gateway, memory, ingestion, and evaluation for the portfolio.",
        lifespan=lifespan,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=resolved.cors_origin_list,
        allow_credentials=False,
        allow_methods=["GET", "POST"],
        allow_headers=["Content-Type", "X-Service-Token"],
        max_age=600,
    )
    if ops_store is not None:
        app.add_middleware(TraceMiddleware, store=ops_store)

    app.include_router(chat_api.router, prefix="/v1", tags=["chat"])
    app.include_router(agent_api.router, prefix="/v1", tags=["agent"])
    app.include_router(agent_api.admin_router, prefix="/v1", tags=["agent-admin"])
    app.include_router(feedback_api.router, prefix="/v1", tags=["feedback"])
    app.include_router(ops_api.public_router, prefix="/v1", tags=["status"])
    app.include_router(ops_api.protected_router, prefix="/v1", tags=["operations"])
    if ops_store is not None:
        app.include_router(live_api.router, prefix="/v1", tags=["operations-live"])
    app.include_router(rag_api.router, prefix="/v1", tags=["rag"])
    app.include_router(gateway_api.protected_router, prefix="/v1", tags=["gateway"])
    app.include_router(webhooks_api.router, prefix="/v1", tags=["webhooks"])

    @app.get("/")
    def root() -> dict[str, Any]:
        return {
            "service": "portfolio-ai",
            "docs": "/docs",
            "health": "/v1/health",
            "version": "0.1.0",
        }

    return app


async def _reconcile_loop(service: RagService, interval_seconds: int) -> None:
    """Periodically re-read GitHub and skip unchanged content hashes."""
    while True:
        await asyncio.sleep(interval_seconds)
        try:
            result = await service.reconcile()
            logger.info("RAG reconciliation completed: %s", result)
        except asyncio.CancelledError:
            raise
        except Exception:
            logger.exception("RAG reconciliation failed")


app = create_app()


if __name__ == "__main__":
    import os

    import uvicorn

    uvicorn.run(
        "portfolio_ai.main:app",
        host="0.0.0.0",
        port=int(os.environ.get("PORT", "8000")),
    )
