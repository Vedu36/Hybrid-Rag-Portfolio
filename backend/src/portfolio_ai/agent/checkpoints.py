"""Checkpoint backend wiring for the agent graph.

SQLite (via ``AsyncSqliteSaver`` + ``aiosqlite``) is the local default. The
factory is intentionally narrow so PostgreSQL can replace SQLite in production
without touching graph code: install ``langgraph-checkpoint-postgres`` and set
``AGENT_CHECKPOINT_BACKEND=postgres`` with a Postgres DSN.

Checkpoints persist *workflow* state only. Durable user memory is stored
separately in Postgres (see :mod:`portfolio_ai.agent.memory`).
"""

from __future__ import annotations

import logging
from collections.abc import AsyncIterator
from contextlib import AsyncExitStack, asynccontextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import Literal

from langgraph.checkpoint.base import BaseCheckpointSaver

logger = logging.getLogger(__name__)

CheckpointKind = Literal["sqlite", "postgres"]


class AgentCheckpointError(RuntimeError):
    """The checkpoint backend could not be configured or opened."""


@dataclass(frozen=True, slots=True)
class CheckpointConfig:
    backend: CheckpointKind = "sqlite"
    sqlite_path: Path = Path(".agent_state/checkpoints.sqlite")
    postgres_dsn: str | None = None


@asynccontextmanager
async def open_checkpointer(
    config: CheckpointConfig,
) -> AsyncIterator[BaseCheckpointSaver[str]]:
    """Open (and set up) the configured checkpointer for the app lifetime."""
    if config.backend == "sqlite":
        async with _open_sqlite(config.sqlite_path) as saver:
            yield saver
        return

    async with _open_postgres(config.postgres_dsn) as saver:
        yield saver


@asynccontextmanager
async def _open_sqlite(path: Path) -> AsyncIterator[BaseCheckpointSaver[str]]:
    from langgraph.checkpoint.sqlite.aio import AsyncSqliteSaver

    try:
        path.parent.mkdir(parents=True, exist_ok=True)
    except OSError as exc:
        raise AgentCheckpointError(
            f"Could not create the checkpoint directory {path.parent}."
        ) from exc
    # Only opening and setup are wrapped. Exceptions raised while the saver is
    # in use must propagate unchanged instead of looking like an open failure.
    async with AsyncExitStack() as stack:
        try:
            saver = await stack.enter_async_context(AsyncSqliteSaver.from_conn_string(str(path)))
            await saver.setup()
        except Exception as exc:  # pragma: no cover - sqlite failures are environmental
            raise AgentCheckpointError("Could not open the SQLite checkpoint database.") from exc
        logger.info("Agent checkpoints: sqlite at %s", path)
        yield saver


@asynccontextmanager
async def _open_postgres(dsn: str | None) -> AsyncIterator[BaseCheckpointSaver[str]]:
    if not dsn:
        raise AgentCheckpointError(
            "AGENT_CHECKPOINT_BACKEND=postgres requires SUPABASE_DB_URL (or a DSN)."
        )
    try:
        from langgraph.checkpoint.postgres.aio import (  # type: ignore[import-not-found]
            AsyncPostgresSaver,
        )
    except ImportError as exc:
        raise AgentCheckpointError(
            "The PostgreSQL checkpointer is not installed. Run "
            "`uv add langgraph-checkpoint-postgres` in backend/ to enable it."
        ) from exc
    async with AsyncExitStack() as stack:
        try:
            saver = await stack.enter_async_context(AsyncPostgresSaver.from_conn_string(dsn))
            await saver.setup()
        except Exception as exc:
            raise AgentCheckpointError(
                "Could not open the PostgreSQL checkpoint database."
            ) from exc
        logger.info("Agent checkpoints: postgres")
        yield saver


__all__ = [
    "AgentCheckpointError",
    "CheckpointConfig",
    "CheckpointKind",
    "open_checkpointer",
]
