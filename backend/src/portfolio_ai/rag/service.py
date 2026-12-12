"""Hybrid RAG service: lifecycle, ingestion, status, search, and answers."""

from __future__ import annotations

import asyncio
import hashlib
import logging
import os
from collections.abc import Sequence
from dataclasses import dataclass
from typing import Any, Self

import httpx

from portfolio_ai.config import Settings, public_host
from portfolio_ai.gateway.answer_cache import (
    AnswerCache,
    filters_fingerprint,
    history_fingerprint,
    result_from_payload,
    result_to_payload,
)
from portfolio_ai.gateway.cache import CacheRegistry
from portfolio_ai.gateway.embedding_cache import CachedEmbeddingProvider
from portfolio_ai.gateway.usage import UsageLedger
from portfolio_ai.gateway.versions import KnowledgeVersionTracker
from portfolio_ai.llm import CompletionResult, LlmGateway
from portfolio_ai.rag.assist import FaithfulnessJudge, GroqClient, ListwiseReranker, QueryRewriter
from portfolio_ai.rag.citations import ABSTENTION_TEXT, VerifiedAnswer, verify_answer
from portfolio_ai.rag.embeddings import EmbeddingError, EmbeddingProvider, build_embedding_provider
from portfolio_ai.rag.github import GitHubClient, GitHubError
from portfolio_ai.rag.models import (
    IngestCounts,
    QueryAudit,
    RunRecord,
    SearchFilter,
    SourceSpec,
    SourceType,
)
from portfolio_ai.rag.pdf import PdfError, build_resume_document, summarize_pdf_error
from portfolio_ai.rag.prompt import build_rag_messages
from portfolio_ai.rag.repository import RagRepository, RagRepositoryError
from portfolio_ai.rag.search import HybridResult, HybridRetriever, RetrievalError
from portfolio_ai.rag.text import DocumentDraft
from portfolio_ai.schemas import (
    IngestionStatus,
    RagCitation,
    RagFilters,
    RagIngestResponse,
    RagIngestRunRef,
    RagRunSummary,
    RagSourceStatus,
    RagStatusResponse,
)

logger = logging.getLogger(__name__)


class RagServiceError(RuntimeError):
    """A sanitized RAG service failure."""


class IngestionBusyError(RagServiceError):
    """Another ingestion run is already active."""


@dataclass(frozen=True, slots=True)
class RagAnswer:
    result: HybridResult
    text: str
    citations: tuple[RagCitation, ...]
    abstained: bool
    reason: str | None
    rejected_markers: tuple[int, ...]
    model: str | None = None
    cache_tier: str | None = None
    prompt_tokens: int = 0
    completion_tokens: int = 0
    generation_latency_ms: int = 0


@dataclass(frozen=True, slots=True)
class _PendingRun:
    run_id: str
    source_type: SourceType


class RagService:
    def __init__(
        self,
        settings: Settings,
        *,
        repository: RagRepository,
        embeddings: EmbeddingProvider,
        github_username: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        cache: CacheRegistry | None = None,
        usage: UsageLedger | None = None,
        versions: KnowledgeVersionTracker | None = None,
    ) -> None:
        self._settings = settings
        self._repository = repository
        self._embeddings = CachedEmbeddingProvider(
            embeddings,
            ttl_seconds=settings.cache_embedding_ttl_seconds,
        )
        self._github_username = github_username
        self._transport = transport
        self._cache = cache
        self._usage = usage
        self._versions = versions or KnowledgeVersionTracker(repository=repository, registry=cache)
        self._answers = (
            AnswerCache(
                cache,
                threshold=settings.cache_semantic_threshold,
                max_entries=settings.cache_semantic_max_entries,
            )
            if cache is not None
            else None
        )
        self._groq = GroqClient(
            settings,
            transport=transport,
            model=settings.gateway_helper_model,
            usage=usage,
        )
        self._retriever = HybridRetriever(
            repository,
            self._embeddings,
            QueryRewriter(self._groq, enabled=settings.rag_query_rewrite),
            ListwiseReranker(self._groq, enabled=settings.rag_llm_rerank),
            settings,
        )
        self._judge = FaithfulnessJudge(self._groq)
        self._ingesting = False
        self._write_lock = asyncio.Lock()
        self._tasks: set[asyncio.Task[Any]] = set()

    @classmethod
    def from_settings(
        cls,
        settings: Settings,
        *,
        github_username: str | None = None,
        transport: httpx.AsyncBaseTransport | None = None,
        cache: CacheRegistry | None = None,
        usage: UsageLedger | None = None,
        versions: KnowledgeVersionTracker | None = None,
    ) -> Self:
        if not settings.supabase_db_url:
            raise RagServiceError("SUPABASE_DB_URL is not configured.")
        embeddings = build_embedding_provider(
            provider=settings.embedding_provider,
            model=settings.embedding_model,
            dimensions=settings.embedding_dimensions,
            cache_dir=settings.embedding_cache_dir,
        )
        repository = RagRepository(
            settings.supabase_db_url,
            min_size=settings.rag_pool_min_size,
            max_size=settings.rag_pool_max_size,
        )
        return cls(
            settings,
            repository=repository,
            embeddings=embeddings,
            github_username=settings.rag_github_username or github_username,
            transport=transport,
            cache=cache,
            usage=usage,
            versions=versions,
        )

    @property
    def configured(self) -> bool:
        return self._settings.rag_configured

    @property
    def embeddings(self) -> EmbeddingProvider:
        return self._embeddings

    @property
    def repository(self) -> RagRepository:
        """Expose the repository so sibling stores share one connection pool."""
        return self._repository

    def open(self) -> None:
        self._repository.open()

    def close(self) -> None:
        for task in list(self._tasks):
            task.cancel()
        self._repository.close()

    async def aclose(self) -> None:
        """Cancel background work, wait for it, then close the repository."""
        tasks = list(self._tasks)
        for task in tasks:
            task.cancel()
        if tasks:
            await asyncio.gather(*tasks, return_exceptions=True)
        self._repository.close()

    async def status(self) -> RagStatusResponse:
        base = RagStatusResponse(
            configured=self._settings.rag_configured,
            reachable=False,
            database_host=public_host(self._settings.supabase_db_url)
            if self._settings.supabase_db_url
            else None,
            embedding_provider=self._settings.embedding_provider,
            embedding_model=self._settings.embedding_model,
            embedding_dimensions=self._settings.embedding_dimensions,
            sources=[],
            documents=0,
            chunks=0,
            last_runs=[],
        )
        if not self._settings.rag_configured:
            return base
        try:
            await asyncio.to_thread(self._repository.ping)
            corpus = await asyncio.to_thread(self._repository.corpus_stats)
            runs = await asyncio.to_thread(self._repository.recent_runs, 8)
        except RagRepositoryError as exc:
            return base.model_copy(update={"error": str(exc)[:300]})
        return RagStatusResponse(
            configured=True,
            reachable=True,
            database_host=base.database_host,
            embedding_provider=self._settings.embedding_provider,
            embedding_model=self._settings.embedding_model,
            embedding_dimensions=self._settings.embedding_dimensions,
            sources=[
                RagSourceStatus(
                    source_type=source.source_type,
                    external_id=source.external_id,
                    label=source.label,
                    uri=source.uri,
                    documents=source.documents,
                    chunks=source.chunks,
                    last_ingested_at=source.last_ingested_at,
                )
                for source in corpus.sources
            ],
            documents=corpus.documents,
            chunks=corpus.chunks,
            last_runs=[_run_summary(run) for run in runs],
        )

    async def start_ingestion(
        self,
        sources: Sequence[SourceType],
        *,
        force: bool = False,
        background: bool = True,
    ) -> RagIngestResponse:
        if not self._settings.rag_configured:
            raise RagServiceError("Hybrid RAG is not configured.")
        if self._ingesting:
            raise IngestionBusyError("An ingestion run is already active.")
        pending: list[_PendingRun] = []
        for source in dict.fromkeys(sources):
            try:
                run_id = await asyncio.to_thread(
                    self._repository.start_run,
                    source,
                    {"force": "true" if force else "false"},
                )
            except RagRepositoryError as exc:
                raise RagServiceError(str(exc)) from exc
            pending.append(_PendingRun(run_id=run_id, source_type=source))

        if not background:
            statuses = await self._process_all(pending, force)
            return RagIngestResponse(
                accepted=True,
                runs=[
                    RagIngestRunRef(
                        run_id=run.run_id,
                        source_type=run.source_type,
                        status=statuses.get(run.run_id, "failed"),
                    )
                    for run in pending
                ],
            )

        self._ingesting = True
        task = asyncio.create_task(self._run_all(pending, force))
        self._tasks.add(task)
        task.add_done_callback(self._tasks.discard)
        return RagIngestResponse(
            accepted=True,
            runs=[
                RagIngestRunRef(
                    run_id=run.run_id,
                    source_type=run.source_type,
                    status="running",
                )
                for run in pending
            ],
        )

    async def ingest_now(
        self,
        sources: Sequence[SourceType],
        *,
        force: bool = False,
    ) -> list[RunRecord]:
        """Run ingestion in the caller's task. Used by tests and operators."""
        await self.start_ingestion(sources, force=force, background=False)
        return await asyncio.to_thread(self._repository.recent_runs, len(sources))

    async def _run_all(self, pending: Sequence[_PendingRun], force: bool) -> None:
        try:
            await self._process_all(pending, force)
        finally:
            self._ingesting = False

    async def _process_all(
        self,
        pending: Sequence[_PendingRun],
        force: bool,
    ) -> dict[str, IngestionStatus]:
        statuses: dict[str, IngestionStatus] = {}
        for run in pending:
            try:
                counts = await self._process_source(run.source_type, force=force)
            except Exception:
                logger.exception("RAG ingestion failed for source %s", run.source_type)
                await asyncio.to_thread(
                    self._repository.fail_run,
                    run.run_id,
                    "Ingestion failed unexpectedly. Check service logs.",
                )
                statuses[run.run_id] = "failed"
                continue
            try:
                status = await asyncio.to_thread(self._repository.finish_run, run.run_id, counts)
                statuses[run.run_id] = status
            except RagRepositoryError:
                logger.warning("Could not persist the ingestion run outcome.")
                statuses[run.run_id] = "failed"
        return statuses

    async def _process_source(self, source_type: SourceType, *, force: bool) -> IngestCounts:
        async with self._write_lock:
            if source_type == "resume":
                counts = await self._ingest_resume(force=force)
            else:
                counts = await self._ingest_github(force=force)
        if counts.documents_indexed > 0:
            await self._invalidate(source_type)
        return counts

    async def _ingest_resume(self, *, force: bool) -> IngestCounts:
        path = self._settings.rag_resume_path
        if path is None:
            return IngestCounts(
                documents_seen=0,
                errors=("resume: RAG_RESUME_PATH is not configured.",),
            )
        try:
            document = await asyncio.to_thread(
                build_resume_document,
                path,
                max_chars=self._settings.rag_chunk_max_chars,
                overlap_chars=self._settings.rag_chunk_overlap_chars,
            )
        except PdfError as exc:
            return IngestCounts(documents_seen=0, errors=(f"resume: {summarize_pdf_error(exc)}",))
        except OSError:
            return IngestCounts(
                documents_seen=0,
                errors=(f"resume: could not read {path.name}.",),
            )
        source_id = await asyncio.to_thread(
            self._repository.ensure_source,
            SourceSpec(
                source_type="resume",
                external_id="resume",
                label="Resume PDF",
                uri=path.name,
                metadata={"format": "pdf"},
            ),
        )
        return await self._store_documents(source_id, [document], force=force)

    def _github_client(self) -> GitHubClient:
        token = self._settings.rag_github_token or os.environ.get("GITHUB_TOKEN")
        return GitHubClient(
            token=token,
            transport=self._transport,
            timeout_seconds=self._settings.rag_github_timeout_seconds,
            cache=self._cache,
            cache_ttl_seconds=self._settings.cache_tool_ttl_seconds,
        )

    async def _ingest_github(self, *, force: bool) -> IngestCounts:
        username = self._github_username
        if not username:
            return IngestCounts(
                documents_seen=0,
                errors=("github: no GitHub username is configured.",),
            )
        client = self._github_client()
        try:
            ingestion = await client.build_documents(
                username,
                max_repos=self._settings.rag_github_max_repos,
                max_file_bytes=self._settings.rag_github_max_file_bytes,
                max_chars=self._settings.rag_chunk_max_chars,
                overlap_chars=self._settings.rag_chunk_overlap_chars,
            )
        except GitHubError as exc:
            return IngestCounts(documents_seen=0, errors=(f"github: {exc}",))
        source_id = await asyncio.to_thread(
            self._repository.ensure_source,
            SourceSpec(
                source_type="github",
                external_id=f"github:{username}",
                label=f"GitHub @{username}",
                uri=f"https://github.com/{username}",
                metadata={"username": username},
            ),
        )
        counts = await self._store_documents(
            source_id,
            list(ingestion.documents),
            force=force,
            seen=len(ingestion.documents) + len(ingestion.errors),
        )
        return IngestCounts(
            documents_seen=counts.documents_seen,
            documents_indexed=counts.documents_indexed,
            documents_skipped=counts.documents_skipped,
            chunks_indexed=counts.chunks_indexed,
            errors=(*ingestion.errors, *counts.errors),
        )

    async def _store_documents(
        self,
        source_id: str,
        documents: Sequence[DocumentDraft],
        *,
        force: bool,
        seen: int | None = None,
    ) -> IngestCounts:
        indexed = 0
        skipped = 0
        chunks = 0
        errors: list[str] = []
        for document in documents:
            try:
                vectors = await asyncio.to_thread(self._embed_document, document)
                status, count = await asyncio.to_thread(
                    self._repository.upsert_document,
                    source_id,
                    document,
                    vectors,
                    force=force,
                )
            except (EmbeddingError, RagRepositoryError) as exc:
                errors.append(f"{document.external_id}: {exc}")
                continue
            if status == "indexed":
                indexed += 1
                chunks += count
            else:
                skipped += 1
        return IngestCounts(
            documents_seen=seen if seen is not None else len(documents),
            documents_indexed=indexed,
            documents_skipped=skipped,
            chunks_indexed=chunks,
            errors=tuple(error[:300] for error in errors),
        )

    def _embed_document(self, document: DocumentDraft) -> list[list[float]]:
        texts = [chunk.content for chunk in document.chunks]
        vectors: list[list[float]] = []
        batch_size = 32
        for start in range(0, len(texts), batch_size):
            vectors.extend(self._embeddings.embed_documents(texts[start : start + batch_size]))
        return vectors

    async def search(
        self,
        query: str,
        *,
        filters: RagFilters | None = None,
        limit: int = 8,
        history: Sequence[tuple[str, str]] = (),
    ) -> HybridResult:
        if not self._settings.rag_configured:
            raise RagServiceError("Hybrid RAG is not configured.")
        search_filter = _to_filter(filters)
        version = await self._versions.current_async()
        cache_key = None
        if self._cache is not None:
            cache_key = self._cache.key(
                "retrieval",
                version,
                query,
                filters_fingerprint(
                    search_filter.source_types, search_filter.kinds, search_filter.metadata
                ),
                history_fingerprint(history),
                limit,
            )
            cached = await self._cache.get_json("retrieval", cache_key)
            if cached is not None:
                return result_from_payload(cached)

        async def compute() -> HybridResult:
            try:
                return await self._retriever.search(
                    query,
                    filters=search_filter,
                    limit=limit,
                    history=history,
                )
            except RetrievalError as exc:
                raise RagServiceError(str(exc)) from exc

        if self._cache is None or cache_key is None:
            return await compute()

        async with self._cache.single_flight(
            cache_key, wait_seconds=self._settings.cache_lock_wait_seconds
        ) as leader:
            if not leader:
                cached = await self._cache.wait_for_json(
                    "retrieval",
                    cache_key,
                    timeout_seconds=self._settings.cache_lock_wait_seconds,
                )
                if cached is not None:
                    return result_from_payload(cached)
            else:
                # Another process may have filled the key while we queued.
                cached = await self._cache.get_json("retrieval", cache_key)
                if cached is not None:
                    return result_from_payload(cached)
            result = await compute()
            await self._cache.set_json(
                cache_key,
                {"version": version, **result_to_payload(result)},
                ttl_seconds=self._settings.cache_retrieval_ttl_seconds,
                dependencies=_dependencies(search_filter),
            )
            return result

    async def answer(
        self,
        question: str,
        *,
        gateway: LlmGateway,
        filters: RagFilters | None = None,
        limit: int | None = None,
        history: Sequence[tuple[str, str]] = (),
    ) -> RagAnswer:
        search_filter = _to_filter(filters)
        effective_limit = limit or self._settings.rag_context_chunks
        # Prompt variants must never share a cached answer, so the prompt version
        # is part of the cache generation, not only of the request messages.
        version = f"{await self._versions.current_async()}:{self._settings.prompt_version}"
        dependencies = _dependencies(search_filter)
        cache_key: str | None = None
        embedding: list[float] | None = None
        if self._answers is not None:
            cache_key = self._answers.exact_key(
                version=version,
                question=question,
                filters=filters_fingerprint(
                    search_filter.source_types, search_filter.kinds, search_filter.metadata
                ),
                history=history_fingerprint(history),
                limit=effective_limit,
                task="answer",
                prompt_version=self._settings.prompt_version,
            )
            cached = await self._answers.get_exact(cache_key, version=version)
            cached_answer = _cached_answer(cached, version, "exact")
            if cached_answer is not None:
                await self._audit(question, filters, cached_answer.result, cached_answer)
                return cached_answer

            try:
                embedding = await asyncio.to_thread(self._embeddings.embed_query, question)
            except EmbeddingError:
                embedding = None
            if embedding:
                semantic = await self._answers.get_semantic(
                    version=version,
                    embedding=embedding,
                )
                cached_answer = _cached_answer(semantic, version, "semantic")
                if cached_answer is not None:
                    await self._audit(question, filters, cached_answer.result, cached_answer)
                    return cached_answer

        async def compute() -> RagAnswer:
            result = await self.search(
                question,
                filters=filters,
                limit=effective_limit,
                history=history,
            )
            if result.abstained:
                answer = _abstained(result)
                await self._audit(question, filters, result, answer)
                return answer

            messages = build_rag_messages(
                result.hits,
                question=question,
                history=history,
                max_chars=self._settings.rag_context_max_chars,
                max_tokens=self._settings.gateway_context_token_budget,
                history_max_tokens=self._settings.gateway_history_token_budget,
                version=self._settings.prompt_version,
            )
            completion = await gateway.complete_with_meta(
                messages,
                task="answer",
                question=question,
                history=history,
                use_cache=True,
                dependencies=dependencies,
            )
            verified = verify_answer(completion.text, result.hits)
            answer = _answer_from_completion(result, verified, completion)
            await self._audit(question, filters, result, answer)
            return answer

        if self._answers is None or cache_key is None:
            return await compute()

        async with self._answers.registry.single_flight(
            cache_key, wait_seconds=self._settings.cache_lock_wait_seconds
        ) as leader:
            if not leader:
                cached = await self._answers.registry.wait_for_json(
                    "answer-exact",
                    cache_key,
                    timeout_seconds=self._settings.cache_lock_wait_seconds,
                )
                cached_answer = _cached_answer(cached, version, "exact")
                if cached_answer is not None:
                    await self._audit(question, filters, cached_answer.result, cached_answer)
                    return cached_answer
            else:
                # Another process may have filled the key while we queued.
                cached = await self._answers.get_exact(cache_key, version=version)
                cached_answer = _cached_answer(cached, version, "exact")
                if cached_answer is not None:
                    await self._audit(question, filters, cached_answer.result, cached_answer)
                    return cached_answer
            answer = await compute()
            await self._answers.store(
                version=version,
                question=question,
                exact_key=cache_key,
                embedding=embedding or [],
                payload=_answer_payload(answer),
                dependencies=dependencies,
                exact_ttl_seconds=self._settings.cache_exact_ttl_seconds,
                semantic_ttl_seconds=self._settings.cache_semantic_ttl_seconds,
                semantic_enabled=not answer.abstained,
            )
            return answer

    async def _invalidate(self, source_type: SourceType) -> None:
        dependency = "resume" if source_type == "resume" else "github"
        result = await self._versions.bump((dependency,))
        logger.info(
            "RAG cache invalidated source=%s keys=%s latency_ms=%s",
            source_type,
            result.keys_deleted if result else 0,
            result.latency_ms if result else None,
        )

    async def invalidate_dependencies(self, dependencies: Sequence[str]) -> dict[str, object]:
        """Manual cache invalidation for operations. Protected by the API layer."""
        result = await self._versions.bump(tuple(dependencies))
        return {
            "dependencies": list(dependencies),
            "keysDeleted": result.keys_deleted if result else 0,
            "latencyMs": result.latency_ms if result else 0.0,
            "invalidatedAt": result.at if result else None,
            "version": await self._versions.current_async(),
        }

    async def reindex_repository(self, repo_name: str) -> IngestCounts:
        """Incrementally reindex one repository after a GitHub webhook."""
        if not self._settings.rag_configured:
            raise RagServiceError("Hybrid RAG is not configured.")
        username = self._github_username
        if not username:
            raise RagServiceError("GitHub ingestion is not configured.")
        run_id = await asyncio.to_thread(
            self._repository.start_run,
            "github",
            {"trigger": "webhook", "repo": repo_name[:120]},
        )
        client = self._github_client()
        try:
            async with self._write_lock:
                ingestion = await client.build_repository_documents(
                    username,
                    repo_name,
                    max_file_bytes=self._settings.rag_github_max_file_bytes,
                    max_chars=self._settings.rag_chunk_max_chars,
                    overlap_chars=self._settings.rag_chunk_overlap_chars,
                )
                if ingestion.documents:
                    source_id = await asyncio.to_thread(
                        self._repository.ensure_source,
                        SourceSpec(
                            source_type="github",
                            external_id=f"github:{username}",
                            label=f"GitHub @{username}",
                            uri=f"https://github.com/{username}",
                            metadata={"username": username},
                        ),
                    )
                    stored = await self._store_documents(
                        source_id,
                        list(ingestion.documents),
                        force=False,
                        seen=len(ingestion.documents) + len(ingestion.errors),
                    )
                    counts = IngestCounts(
                        documents_seen=stored.documents_seen,
                        documents_indexed=stored.documents_indexed,
                        documents_skipped=stored.documents_skipped,
                        chunks_indexed=stored.chunks_indexed,
                        errors=(*ingestion.errors, *stored.errors),
                    )
                else:
                    counts = IngestCounts(
                        documents_seen=len(ingestion.errors),
                        errors=ingestion.errors
                        or (f"{repo_name}: no indexable documents were produced.",),
                    )
        except (GitHubError, RagRepositoryError) as exc:
            await asyncio.to_thread(self._repository.fail_run, run_id, str(exc))
            raise RagServiceError(str(exc)) from exc
        except Exception:
            await asyncio.to_thread(
                self._repository.fail_run,
                run_id,
                "Webhook reindexing failed unexpectedly.",
            )
            raise
        await asyncio.to_thread(self._repository.finish_run, run_id, counts)
        if counts.documents_indexed > 0:
            await self._versions.bump(("github", f"github:{repo_name}"))
        return counts

    def reindex_in_background(self, repo_name: str) -> None:
        task = asyncio.create_task(self.reindex_repository(repo_name))
        self._tasks.add(task)
        task.add_done_callback(self._log_task)

    @staticmethod
    def _log_task(task: asyncio.Task[Any]) -> None:
        _ = task.exception() if not task.cancelled() else None
        if not task.cancelled() and task.exception() is not None:
            logger.warning("Background RAG reindex failed: %s", type(task.exception()).__name__)

    async def reconcile(self, *, background: bool = False) -> dict[str, object]:
        """Scheduled reconciliation: re-read GitHub and skip unchanged hashes."""
        if not self._settings.rag_configured:
            return {"accepted": False, "reason": "rag_not_configured"}
        if self._ingesting:
            return {"accepted": False, "reason": "ingestion_busy"}
        try:
            response = await self.start_ingestion(["github"], force=False, background=background)
        except IngestionBusyError:
            return {"accepted": False, "reason": "ingestion_busy"}
        except RagServiceError as exc:
            return {"accepted": False, "reason": str(exc)[:200]}
        return {
            "accepted": response.accepted,
            "runs": [
                {
                    "runId": run.run_id,
                    "sourceType": run.source_type,
                    "status": run.status,
                }
                for run in response.runs
            ],
        }

    def cache_snapshot(self) -> dict[str, object]:
        snapshot: dict[str, object] = {
            "versions": self._versions.snapshot(),
            "embeddings": self._embeddings.snapshot(),
        }
        if self._cache is not None:
            snapshot["cache"] = self._cache.snapshot()
        return snapshot

    async def _audit(
        self,
        question: str,
        filters: RagFilters | None,
        result: HybridResult,
        answer: RagAnswer,
    ) -> None:
        audit = QueryAudit(
            query_hash=hashlib.sha256(question.encode("utf-8")).hexdigest(),
            filters=_to_filter(filters).metadata,
            retrieval_mode=result.retrieval_mode,
            rerank_mode=result.rerank_mode,
            dense_hits=result.dense_hits,
            lexical_hits=result.lexical_hits,
            fused_hits=result.fused_hits,
            citations=len(answer.citations),
            abstained=answer.abstained,
            latency_ms=result.latency_ms,
        )
        try:
            await asyncio.to_thread(self._repository.record_query, audit)
        except Exception:
            logger.warning("RAG query audit could not be recorded.")

    @property
    def judge(self) -> FaithfulnessJudge:
        return self._judge


def _abstained(result: HybridResult) -> RagAnswer:
    return RagAnswer(
        result=result,
        text=ABSTENTION_TEXT,
        citations=(),
        abstained=True,
        reason="insufficient_evidence",
        rejected_markers=(),
    )


def _dependencies(filters: SearchFilter) -> tuple[str, ...]:
    if not filters.source_types:
        return ("resume", "github")
    dependencies: list[str] = []
    for source_type in filters.source_types:
        dependency = "resume" if source_type == "resume" else "github"
        if dependency not in dependencies:
            dependencies.append(dependency)
    return tuple(dependencies)


def _answer_from_completion(
    result: HybridResult,
    verified: VerifiedAnswer,
    completion: CompletionResult,
) -> RagAnswer:
    return RagAnswer(
        result=result,
        text=verified.text,
        citations=verified.citations,
        abstained=verified.abstained,
        reason=verified.reason,
        rejected_markers=verified.rejected_markers,
        model=completion.model,
        cache_tier=completion.cache_tier,
        prompt_tokens=completion.prompt_tokens,
        completion_tokens=completion.completion_tokens,
        generation_latency_ms=completion.latency_ms,
    )


def _answer_payload(answer: RagAnswer) -> dict[str, object]:
    return {
        "result": result_to_payload(answer.result),
        "text": answer.text,
        "citations": [citation.model_dump(by_alias=True) for citation in answer.citations],
        "abstained": answer.abstained,
        "reason": answer.reason,
        "rejectedMarkers": list(answer.rejected_markers),
        "model": answer.model,
        "promptTokens": answer.prompt_tokens,
        "completionTokens": answer.completion_tokens,
    }


def _int(value: object) -> int:
    return int(value) if isinstance(value, int) and not isinstance(value, bool) else 0


def _cached_answer(
    payload: dict[str, object] | None,
    version: str,
    cache_tier: str,
) -> RagAnswer | None:
    if payload is None or payload.get("version") != version:
        return None
    result_payload = payload.get("result")
    if not isinstance(result_payload, dict):
        return None
    result = result_from_payload(result_payload)
    text = payload.get("text")
    if not isinstance(text, str) or not text:
        return None
    verified = verify_answer(text, result.hits)
    if verified.abstained and not bool(payload.get("abstained")):
        # A cached non-abstained answer must still carry resolvable citations.
        return None
    if not verified.abstained and not verified.citations:
        return None
    citations = verified.citations
    return RagAnswer(
        result=result,
        text=verified.text,
        citations=citations,
        abstained=verified.abstained,
        reason=verified.reason,
        rejected_markers=verified.rejected_markers,
        model=str(payload["model"]) if payload.get("model") else None,
        cache_tier=cache_tier,
        prompt_tokens=_int(payload.get("promptTokens")),
        completion_tokens=_int(payload.get("completionTokens")),
    )


def _to_filter(filters: RagFilters | None) -> SearchFilter:
    if filters is None:
        return SearchFilter()
    return SearchFilter(
        source_types=tuple(filters.source_types or ()),
        kinds=tuple(filters.kinds or ()),
        metadata=dict(filters.metadata or {}),
    )


def _run_summary(run: RunRecord) -> RagRunSummary:
    return RagRunSummary(
        run_id=run.id,
        source_type=run.source_type,
        status=run.status,
        started_at=run.started_at,
        finished_at=run.finished_at,
        documents_seen=run.documents_seen,
        documents_indexed=run.documents_indexed,
        documents_skipped=run.documents_skipped,
        chunks_indexed=run.chunks_indexed,
        errors=list(run.errors),
    )


__all__ = [
    "IngestionBusyError",
    "RagAnswer",
    "RagService",
    "RagServiceError",
]
