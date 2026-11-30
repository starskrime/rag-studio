# syntax=docker/dockerfile:1
# Build context is backend/; compose adds the repo's examples/ as the `examples` context. Targets: `api` (no pdf group) and `worker` (pdf group).
FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /uvx /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH" PYTHONUNBUFFERED=1 \
    TIKTOKEN_CACHE_DIR=/opt/tiktoken
WORKDIR /app

FROM base AS api
COPY pyproject.toml uv.lock ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --no-dev
COPY app ./app
COPY --from=examples . ./examples
COPY alembic.ini ./
COPY migrations ./migrations
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --no-dev
# Pre-warm the chunking tokenizers so token windows and previews work offline.
RUN python -c "import tiktoken; tiktoken.get_encoding('cl100k_base')"
RUN python -c "import tiktoken; tiktoken.get_encoding('o200k_base')"
# Last, so a new commit does not invalidate the layers above.
ARG GIT_REVISION=unknown
ENV GIT_REVISION=$GIT_REVISION
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]

FROM base AS worker
# Stops `uv run` in `compose exec` from re-syncing the environment.
ENV UV_NO_SYNC=1
RUN apt-get update \
    && apt-get install -y --no-install-recommends \
       poppler-utils tesseract-ocr libmagic1 libgl1 libglib2.0-0 \
    && rm -rf /var/lib/apt/lists/*
COPY pyproject.toml uv.lock ./
# dev stays on: the worker image runs the integration tests and the spike scripts.
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --frozen --no-install-project --group pdf
COPY app ./app
COPY --from=examples . ./examples
COPY alembic.ini ./
COPY migrations ./migrations
COPY tests ./tests
RUN --mount=type=cache,target=/root/.cache/uv uv sync --locked --group pdf
# Pre-warm the chunking tokenizers so token windows and previews work offline.
RUN python -c "import tiktoken; tiktoken.get_encoding('cl100k_base')"
RUN python -c "import tiktoken; tiktoken.get_encoding('o200k_base')"
ARG GIT_REVISION=unknown
ENV GIT_REVISION=$GIT_REVISION
CMD ["celery", "-A", "app.worker", "worker", "--loglevel=info"]
