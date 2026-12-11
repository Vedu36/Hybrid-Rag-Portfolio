"""Postgres repository for sources, documents, chunks, runs, and retrieval.

All SQL is parameterized. Metadata filters use JSONB containment, which keeps
user input out of identifiers. The vector is sent as a literal built only from
validated floats because psycopg has no built-in pgvector adapter here.
"""

from __future__ import annotations

import logging
import math
import time
from collections.abc import Sequence
from datetime import datetime
from typing import Any, Literal, cast

from psycopg import Connection
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from psycopg_pool import ConnectionPool

from portfolio_ai.rag.models import (
    ChunkRecord,
    CorpusStats,
    IngestCounts,
    QueryAudit,
    RunRecord,
    RunStatus,
    SearchFilter,
    SourceCount,
    SourceSpec,
    SourceType,
)
from portfolio_ai.rag.text import DocumentDraft, term_frequencies

logger = logging.getLogger(__name__)

UpsertStatus = Literal["indexed", "skipped"]

_JOIN = """
    from rag_chunks c
    join rag_documents d on d.id = c.document_id
    join rag_sources s on s.id = d.source_id
"""

_SELECT_CHUNK = """
    select c.id::text as id,
           c.document_id::text as document_id,
           d.external_id as document_external_id,
           coalesce(c.title, '') as title,
           d.title as document_title,
           s.source_type as source_type,
           s.label as source_label,
           d.uri as uri,
           c.kind as kind,
           c.content as content,
           c.metadata as metadata,
           c.token_count as token_count
"""


class RagRepositoryError(RuntimeError):
    """A sanitized database failure."""


def _iso(value: object) -> str | None:
    if isinstance(value, datetime):
        return value.isoformat()
    if isinstance(value, str):
        return value
    return None


def _filter_sql(
    filters: SearchFilter,
    *,
    chunk_alias: str = "c",
    document_alias: str = "d",
    source_alias: str = "s",
) -> tuple[str, list[Any]]:
    clauses: list[str] = []
    params: list[Any] = []
    if filters.source_types:
        clauses.append(f"{source_alias}.source_type = any(%s::text[])")
        params.append(list(filters.source_types))
    if filters.kinds:
        clauses.append(f"{chunk_alias}.kind = any(%s::text[])")
        params.append(list(filters.kinds))
    if filters.metadata:
        clauses.append(f"{chunk_alias}.metadata @> %s::jsonb")
        params.append(Jsonb(filters.metadata))
    return (" and ".join(clauses) if clauses else "true"), params


def _vector_literal(values: Sequence[float]) -> str:
    if not values or len(values) > 4096:
        raise RagRepositoryError("The embedding vector is empty or too large.")
    cleaned: list[str] = []
    for value in values:
        number = float(value)
        if not math.isfinite(number):
            raise RagRepositoryError("The embedding vector contains a non-finite value.")
        cleaned.append(f"{number:.7f}")
    return "[" + ",".join(cleaned) + "]"


def _metadata(row: object) -> dict[str, str]:
    if not isinstance(row, dict):
        return {}
    return {
        str(key): str(value)[:200]
        for key, value in row.items()
        if isinstance(key, str) and value is not None
    }


def _chunk_record(row: dict[str, Any]) -> ChunkRecord:
    return ChunkRecord(
        id=str(row["id"]),
        document_id=str(row["document_id"]),
        document_external_id=str(row["document_external_id"]),
        title=str(row["title"]),
        document_title=str(row["document_title"]),
        source_type=cast(SourceType, str(row["source_type"])),
        source_label=str(row["source_label"]),
        uri=str(row["uri"]) if row["uri"] else None,
        kind=str(row["kind"]),
        content=str(row["content"]),
        metadata=_metadata(row["metadata"]),
        token_count=int(row["token_count"]),
    )


class RagRepository:
    def __init__(
        self,
        db_url: str,
        *,
        min_size: int = 1,
        max_size: int = 4,
        connect_timeout: float = 10.0,
    ) -> None:
        self._pool: ConnectionPool[Connection[Any]] = ConnectionPool(
            conninfo=db_url,
            min_size=min_size,
            max_size=max_size,
            # Supabase transaction pooling does not support prepared statements.
            kwargs={
                "prepare_threshold": None,
                "connect_timeout": connect_timeout,
                "row_factory": dict_row,
            },
            open=False,
            name="portfolio-rag",
        )

    def open(self) -> None:
        self._pool.open(wait=False)

    @property
    def pool(self) -> ConnectionPool[Connection[Any]]:
        """The shared pool, so sibling repositories reuse this connection pool."""
        return self._pool

    def close(self) -> None:
        self._pool.close()

    def ping(self) -> int:
        started = time.perf_counter()
        try:
            with self._pool.connection() as conn:
                conn.execute("select 1")
        except Exception as exc:
            raise RagRepositoryError("The RAG database is not reachable.") from exc
        return round((time.perf_counter() - started) * 1000)

    def ensure_source(self, spec: SourceSpec) -> str:
        try:
            with self._pool.connection() as conn:
                row = conn.execute(
                    """
                    insert into rag_sources (source_type, external_id, label, uri, metadata)
                    values (%s, %s, %s, %s, %s)
                    on conflict (source_type, external_id) do update
                    set label = excluded.label,
                        uri = excluded.uri,
                        metadata = excluded.metadata,
                        updated_at = now()
                    returning id::text
                    """,
                    (
                        spec.source_type,
                        spec.external_id,
                        spec.label,
                        spec.uri,
                        Jsonb(spec.metadata),
                    ),
                ).fetchone()
        except Exception as exc:
            raise RagRepositoryError("Could not register the RAG source.") from exc
        if not row:
            raise RagRepositoryError("The RAG source was not returned after insert.")
        return str(row["id"])

    def start_run(self, source_type: SourceType, metadata: dict[str, str] | None = None) -> str:
        try:
            with self._pool.connection() as conn:
                row = conn.execute(
                    """
                    insert into rag_ingestion_runs (source_type, status, metadata)
                    values (%s, 'running', %s)
                    returning id::text
                    """,
                    (source_type, Jsonb(metadata or {})),
                ).fetchone()
        except Exception as exc:
            raise RagRepositoryError("Could not start the ingestion run.") from exc
        if not row:
            raise RagRepositoryError("The ingestion run was not created.")
        return str(row["id"])

    def finish_run(self, run_id: str, counts: IngestCounts) -> RunStatus:
        if counts.errors:
            status: RunStatus = (
                "partial" if counts.documents_indexed or counts.documents_skipped else "failed"
            )
        else:
            status = "succeeded"
        try:
            with self._pool.connection() as conn:
                conn.execute(
                    """
                    update rag_ingestion_runs
                    set status = %s,
                        finished_at = now(),
                        documents_seen = %s,
                        documents_indexed = %s,
                        documents_skipped = %s,
                        chunks_indexed = %s,
                        errors = %s
                    where id = %s
                    """,
                    (
                        status,
                        counts.documents_seen,
                        counts.documents_indexed,
                        counts.documents_skipped,
                        counts.chunks_indexed,
                        Jsonb(list(counts.errors)),
                        run_id,
                    ),
                )
        except Exception as exc:
            raise RagRepositoryError("Could not finish the ingestion run.") from exc
        return status

    def fail_run(self, run_id: str, error: str) -> None:
        try:
            with self._pool.connection() as conn:
                conn.execute(
                    """
                    update rag_ingestion_runs
                    set status = 'failed', finished_at = now(), errors = %s
                    where id = %s
                    """,
                    (Jsonb([error[:300]]), run_id),
                )
        except Exception as exc:
            raise RagRepositoryError("Could not mark the ingestion run failed.") from exc

    def upsert_document(
        self,
        source_id: str,
        document: DocumentDraft,
        embeddings: Sequence[Sequence[float]],
        *,
        force: bool = False,
    ) -> tuple[UpsertStatus, int]:
        if len(embeddings) != len(document.chunks):
            raise RagRepositoryError("The embedding count does not match the chunk count.")
        try:
            with self._pool.connection() as conn, conn.transaction():
                existing = conn.execute(
                    """
                    select id::text, content_hash
                    from rag_documents
                    where source_id = %s and external_id = %s
                    """,
                    (source_id, document.external_id),
                ).fetchone()

                if existing and existing["content_hash"] == document.content_hash and not force:
                    return "skipped", 0

                duplicate = conn.execute(
                    """
                    select id::text from rag_documents
                    where source_id = %s and content_hash = %s and external_id <> %s
                    """,
                    (source_id, document.content_hash, document.external_id),
                ).fetchone()
                if duplicate:
                    return "skipped", 0

                metadata = Jsonb(document.metadata)
                if existing:
                    document_id = str(existing["id"])
                    conn.execute(
                        """
                        update rag_documents
                        set title = %s, uri = %s, content_hash = %s,
                            metadata = %s, updated_at = now()
                        where id = %s
                        """,
                        (
                            document.title,
                            document.uri,
                            document.content_hash,
                            metadata,
                            document_id,
                        ),
                    )
                    conn.execute(
                        "delete from rag_chunks where document_id = %s",
                        (document_id,),
                    )
                else:
                    row = conn.execute(
                        """
                        insert into rag_documents
                            (source_id, external_id, title, uri, content_hash, metadata)
                        values (%s, %s, %s, %s, %s, %s)
                        returning id::text
                        """,
                        (
                            source_id,
                            document.external_id,
                            document.title,
                            document.uri,
                            document.content_hash,
                            metadata,
                        ),
                    ).fetchone()
                    if not row:
                        raise RagRepositoryError("The document insert returned no id.")
                    document_id = str(row["id"])

                for chunk, vector in zip(document.chunks, embeddings, strict=True):
                    chunk_row = conn.execute(
                        """
                        insert into rag_chunks
                            (document_id, chunk_index, kind, title, content,
                             content_hash, token_count, metadata, embedding)
                        values (%s, %s, %s, %s, %s, %s, %s, %s, %s::vector)
                        returning id::text
                        """,
                        (
                            document_id,
                            chunk.index,
                            chunk.kind,
                            chunk.title,
                            chunk.content,
                            chunk.content_hash,
                            chunk.token_count,
                            Jsonb(chunk.metadata),
                            _vector_literal(vector),
                        ),
                    ).fetchone()
                    if not chunk_row:
                        raise RagRepositoryError("The chunk insert returned no id.")
                    chunk_id = str(chunk_row["id"])
                    term_rows = [
                        (chunk_id, term, frequency)
                        for term, frequency in sorted(
                            term_frequencies(chunk.content).items(),
                            key=lambda item: (-item[1], item[0]),
                        )
                        if len(term) <= 64
                    ][:500]
                    if term_rows:
                        with conn.cursor() as cursor:
                            cursor.executemany(
                                """
                                insert into rag_chunk_terms (chunk_id, term, term_freq)
                                values (%s, %s, %s)
                                """,
                                term_rows,
                            )

                conn.execute(
                    """
                    update rag_sources
                    set last_ingested_at = now(), updated_at = now()
                    where id = %s
                    """,
                    (source_id,),
                )
        except RagRepositoryError:
            raise
        except Exception as exc:
            raise RagRepositoryError("Could not store the RAG document.") from exc
        return "indexed", len(document.chunks)

    def knowledge_version(self) -> str:
        """Digest every indexed source, its last ingestion, and corpus size.

        The digest is stable between ingestion writes and changes after any
        upsert that updates a source. It is intentionally cheap: one aggregate
        query with two correlated counts.
        """
        try:
            with self._pool.connection() as conn:
                row = conn.execute(
                    """
                    select coalesce(md5(string_agg(part, '|' order by part)), 'empty') as version
                    from (
                        select s.source_type || ':' || s.external_id || ':' ||
                               coalesce(s.last_ingested_at::text, '') || ':' ||
                               (select count(*)::text from rag_documents d
                                where d.source_id = s.id) || ':' ||
                               (select count(*)::text
                                from rag_chunks c
                                join rag_documents d2 on d2.id = c.document_id
                                where d2.source_id = s.id) as part
                        from rag_sources s
                    ) parts
                    """
                ).fetchone()
        except Exception as exc:
            raise RagRepositoryError("Could not compute the knowledge version.") from exc
        if not row:
            return "empty"
        return str(row["version"])

    def corpus_stats(self) -> CorpusStats:
        try:
            with self._pool.connection() as conn:
                rows = conn.execute(
                    """
                    select s.source_type as source_type,
                           s.external_id as external_id,
                           s.label as label,
                           s.uri as uri,
                           count(distinct d.id)::int as documents,
                           count(c.id)::int as chunks,
                           s.last_ingested_at as last_ingested_at
                    from rag_sources s
                    left join rag_documents d on d.source_id = s.id
                    left join rag_chunks c on c.document_id = d.id
                    group by s.id, s.source_type, s.external_id, s.label, s.uri,
                             s.last_ingested_at
                    order by s.source_type, s.label
                    """
                ).fetchall()
        except Exception as exc:
            raise RagRepositoryError("Could not read the RAG corpus status.") from exc
        sources = tuple(
            SourceCount(
                source_type=cast(SourceType, str(row["source_type"])),
                external_id=str(row["external_id"]),
                label=str(row["label"]),
                uri=str(row["uri"]) if row["uri"] else None,
                documents=int(row["documents"]),
                chunks=int(row["chunks"]),
                last_ingested_at=_iso(row["last_ingested_at"]),
            )
            for row in rows
        )
        return CorpusStats(
            documents=sum(source.documents for source in sources),
            chunks=sum(source.chunks for source in sources),
            sources=sources,
        )

    def recent_runs(self, limit: int = 10) -> list[RunRecord]:
        try:
            with self._pool.connection() as conn:
                rows = conn.execute(
                    """
                    select id::text as id, source_type, status,
                           started_at, finished_at,
                           documents_seen, documents_indexed, documents_skipped,
                           chunks_indexed, errors
                    from rag_ingestion_runs
                    order by started_at desc
                    limit %s
                    """,
                    (limit,),
                ).fetchall()
        except Exception as exc:
            raise RagRepositoryError("Could not read ingestion runs.") from exc
        records: list[RunRecord] = []
        for row in rows:
            raw_errors = row["errors"]
            errors = (
                tuple(str(item)[:300] for item in raw_errors)
                if isinstance(raw_errors, list)
                else ()
            )
            records.append(
                RunRecord(
                    id=str(row["id"]),
                    source_type=cast(SourceType, str(row["source_type"])),
                    status=cast(RunStatus, str(row["status"])),
                    started_at=_iso(row["started_at"]) or "",
                    finished_at=_iso(row["finished_at"]),
                    documents_seen=int(row["documents_seen"]),
                    documents_indexed=int(row["documents_indexed"]),
                    documents_skipped=int(row["documents_skipped"]),
                    chunks_indexed=int(row["chunks_indexed"]),
                    errors=errors,
                )
            )
        return records

    def dense_search(
        self,
        vector: Sequence[float],
        filters: SearchFilter,
        *,
        limit: int,
    ) -> list[ChunkRecord]:
        where, params = _filter_sql(filters)
        literal = _vector_literal(vector)
        sql = f"""
            {_SELECT_CHUNK},
                   1 - (c.embedding <=> %s::vector) as dense_score
            {_JOIN}
            where c.embedding is not null and {where}
            order by c.embedding <=> %s::vector
            limit %s
        """
        try:
            with self._pool.connection() as conn:
                rows = conn.execute(
                    sql,
                    [literal, *params, literal, limit],
                ).fetchall()
        except Exception as exc:
            raise RagRepositoryError("Dense retrieval failed.") from exc
        return [
            _chunk_record(row).with_scores(dense_score=float(row["dense_score"])) for row in rows
        ]

    def lexical_rows(
        self,
        terms: Sequence[str],
        filters: SearchFilter,
        *,
        limit: int = 20_000,
    ) -> tuple[list[dict[str, Any]], int, float]:
        """Fetch BM25 term rows plus live corpus size and average length."""
        if not terms:
            return [], 0, 0.0
        where, params = _filter_sql(filters)
        where_inner, params_inner = _filter_sql(
            filters,
            chunk_alias="c2",
            document_alias="d2",
            source_alias="s2",
        )
        sql = f"""
            with q as (select distinct term from unnest(%s::text[]) as term),
            df as (
                select t2.term, count(*)::int as df
                from rag_chunk_terms t2
                join rag_chunks c2 on c2.id = t2.chunk_id
                join rag_documents d2 on d2.id = c2.document_id
                join rag_sources s2 on s2.id = d2.source_id
                where t2.term in (select term from q) and {where_inner}
                group by t2.term
            )
            select t.chunk_id::text as chunk_id,
                   t.term as term,
                   t.term_freq as term_freq,
                   c.token_count as doc_length,
                   df.df as document_frequency
            from rag_chunk_terms t
            join rag_chunks c on c.id = t.chunk_id
            join rag_documents d on d.id = c.document_id
            join rag_sources s on s.id = d.source_id
            join df on df.term = t.term
            where t.term in (select term from q) and {where}
            order by t.term
            limit %s
        """
        try:
            with self._pool.connection() as conn:
                corpus = conn.execute(
                    f"""
                    select count(*)::int as n,
                           coalesce(avg(c.token_count), 0)::float as avg_length
                    {_JOIN}
                    where {where}
                    """,
                    params,
                ).fetchone()
                rows = conn.execute(
                    sql,
                    [list(terms), *params_inner, *params, limit],
                ).fetchall()
        except Exception as exc:
            raise RagRepositoryError("Lexical retrieval failed.") from exc
        if not corpus:
            return [], 0, 0.0
        return (
            [dict(row) for row in rows],
            int(corpus["n"]),
            float(corpus["avg_length"]),
        )

    def chunks_by_ids(
        self,
        chunk_ids: Sequence[str],
        filters: SearchFilter | None = None,
    ) -> list[ChunkRecord]:
        if not chunk_ids:
            return []
        where, params = _filter_sql(filters or SearchFilter())
        sql = f"""
            {_SELECT_CHUNK}
            {_JOIN}
            where c.id = any(%s::uuid[]) and {where}
        """
        try:
            with self._pool.connection() as conn:
                rows = conn.execute(sql, [list(chunk_ids), *params]).fetchall()
        except Exception as exc:
            raise RagRepositoryError("Could not load retrieved chunks.") from exc
        by_id = {str(row["id"]): _chunk_record(row) for row in rows}
        return [by_id[chunk_id] for chunk_id in chunk_ids if chunk_id in by_id]

    def record_query(self, audit: QueryAudit) -> None:
        try:
            with self._pool.connection() as conn:
                conn.execute(
                    """
                    insert into rag_query_runs
                        (query_hash, filters, retrieval_mode, rerank_mode,
                         dense_hits, lexical_hits, fused_hits, citations,
                         abstained, latency_ms)
                    values (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s)
                    """,
                    (
                        audit.query_hash,
                        Jsonb(audit.filters),
                        audit.retrieval_mode,
                        audit.rerank_mode,
                        audit.dense_hits,
                        audit.lexical_hits,
                        audit.fused_hits,
                        audit.citations,
                        audit.abstained,
                        audit.latency_ms,
                    ),
                )
        except Exception:
            # Audit failures must not break an answer; log without payload data.
            logger.warning("Could not record the RAG query audit row.")


__all__ = ["RagRepository", "RagRepositoryError", "UpsertStatus"]
