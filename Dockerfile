# syntax=docker/dockerfile:1
FROM python:3.12-slim AS base
COPY --from=ghcr.io/astral-sh/uv:0.5 /uv /usr/local/bin/uv

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    PATH="/opt/venv/bin:$PATH"

WORKDIR /app

# Dependencies first for better layer caching.
COPY pyproject.toml uv.lock README.md ./
RUN uv sync --frozen --no-dev --no-install-project --extra postgres --extra llm

COPY agent ./agent
COPY app ./app
COPY benchmark ./benchmark
COPY eval ./eval
COPY data/eval_traces.json ./data/eval_traces.json
RUN uv sync --frozen --no-dev --extra postgres --extra llm

# Run as an unprivileged user; only the data directory is writable.
RUN groupadd --system app && useradd --system --gid app --home /app app \
    && chown -R app:app /app/data
USER app

ENV RCA_DATABASE_URL=sqlite:////app/data/app.db
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=3s --start-period=10s \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/healthz')"
CMD ["uvicorn", "app.main:app", "--host", "0.0.0.0", "--port", "8000"]
