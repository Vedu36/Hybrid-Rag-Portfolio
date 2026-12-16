FROM python:3.12-slim

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    PATH="/app/.venv/bin:$PATH" \
    EMBEDDING_CACHE_DIR=/app/.fastembed

WORKDIR /app

RUN pip install --no-cache-dir uv \
    && useradd --create-home --uid 10001 appuser

# Install dependencies first so Docker can cache them independently of source.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY src ./src
COPY content ./content
COPY evals ./evals
COPY resume.pdf ./resume.pdf
RUN uv sync --frozen --no-dev

# Bake the local embedding model into the image. Without this the first RAG
# request or ingestion run downloads ~130 MB from Hugging Face at runtime and
# fails outright if the model host is unreachable.
RUN python -c "from portfolio_ai.config import Settings; from portfolio_ai.rag.embeddings import build_embedding_provider; s = Settings(); p = build_embedding_provider(provider=s.embedding_provider, model=s.embedding_model, dimensions=s.embedding_dimensions, cache_dir=s.embedding_cache_dir); p.embed_query('warmup')"

RUN chown -R appuser:appuser /app

USER appuser

EXPOSE 8000

HEALTHCHECK --interval=30s --timeout=5s --start-period=15s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/v1/health', timeout=4)"

CMD sh -c 'uvicorn portfolio_ai.main:app --host 0.0.0.0 --port ${PORT:-8000}'
