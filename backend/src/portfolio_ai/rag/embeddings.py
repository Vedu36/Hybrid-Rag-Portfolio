"""Local embedding providers.

Generation and embedding are deliberately separate: the chat provider can be
Ollama, Groq, or any OpenAI-compatible endpoint, while embeddings stay local and
deterministic through FastEmbed (ONNX). The vector width is fixed by the database
schema, so a mismatch fails loudly instead of silently corrupting the index.
"""

from __future__ import annotations

import math
import threading
from collections.abc import Iterable, Sequence
from pathlib import Path
from typing import Any, Protocol


class EmbeddingError(RuntimeError):
    """Raised when embeddings cannot be produced or violate the schema."""


class EmbeddingProvider(Protocol):
    model: str
    dimensions: int

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]: ...

    def embed_query(self, text: str) -> list[float]: ...


def _normalized(values: list[float]) -> list[float]:
    norm = math.sqrt(sum(value * value for value in values))
    if not math.isfinite(norm) or norm <= 0:
        raise EmbeddingError("The embedding model returned a non-finite vector.")
    return [value / norm for value in values]


class FastEmbedProvider:
    """Lazy local sentence embeddings backed by FastEmbed."""

    def __init__(
        self,
        *,
        model: str = "BAAI/bge-small-en-v1.5",
        dimensions: int = 384,
        cache_dir: Path | None = None,
    ) -> None:
        self.model = model
        self.dimensions = dimensions
        self._cache_dir = str(cache_dir) if cache_dir else None
        self._engine: object | None = None
        self._lock = threading.Lock()

    def _load(self) -> object:
        if self._engine is not None:
            return self._engine
        with self._lock:
            if self._engine is not None:
                return self._engine
            try:
                from fastembed import TextEmbedding
            except ImportError as exc:  # pragma: no cover - dependency is declared
                raise EmbeddingError("FastEmbed is not installed.") from exc
            try:
                engine = TextEmbedding(model_name=self.model, cache_dir=self._cache_dir)
                size = int(engine.embedding_size)
            except Exception as exc:
                raise EmbeddingError(
                    f"Could not load the embedding model {self.model}. "
                    "Check network access for the first download and the model name."
                ) from exc
            if size != self.dimensions:
                raise EmbeddingError(
                    f"Embedding model {self.model} produces {size} dimensions but the "
                    f"database schema expects {self.dimensions}. Change EMBEDDING_MODEL, "
                    "EMBEDDING_DIMENSIONS, and the vector column together."
                )
            self._engine = engine
            return engine

    def _convert(self, vectors: Iterable[Any]) -> list[list[float]]:
        result: list[list[float]] = []
        for vector in vectors:
            values = [float(value) for value in vector]
            if len(values) != self.dimensions:
                raise EmbeddingError(
                    f"Embedding dimension mismatch: expected {self.dimensions}, "
                    f"received {len(values)}."
                )
            result.append(_normalized(values))
        return result

    def embed_documents(self, texts: Sequence[str]) -> list[list[float]]:
        if not texts:
            return []
        engine = self._load()
        try:
            vectors = engine.passage_embed(list(texts))  # type: ignore[attr-defined]
        except Exception as exc:
            raise EmbeddingError("Local document embedding failed.") from exc
        converted = self._convert(vectors)
        if len(converted) != len(texts):
            raise EmbeddingError("The embedding model returned the wrong number of vectors.")
        return converted

    def embed_query(self, text: str) -> list[float]:
        if not text.strip():
            raise EmbeddingError("Cannot embed an empty query.")
        engine = self._load()
        try:
            vectors = self._convert(engine.query_embed(text))  # type: ignore[attr-defined]
        except EmbeddingError:
            raise
        except Exception as exc:
            raise EmbeddingError("Local query embedding failed.") from exc
        if not vectors:
            raise EmbeddingError("The embedding model returned no query vector.")
        return vectors[0]


def build_embedding_provider(
    *,
    provider: str,
    model: str,
    dimensions: int,
    cache_dir: Path | None = None,
) -> EmbeddingProvider:
    if provider != "fastembed":
        raise EmbeddingError(f"Unsupported embedding provider: {provider!r}.")
    return FastEmbedProvider(model=model, dimensions=dimensions, cache_dir=cache_dir)


__all__ = [
    "EmbeddingError",
    "EmbeddingProvider",
    "FastEmbedProvider",
    "build_embedding_provider",
]
