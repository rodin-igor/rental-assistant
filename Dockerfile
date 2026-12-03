FROM python:3.13-slim AS base

WORKDIR /app

FROM base AS dependencies

COPY --from=ghcr.io/astral-sh/uv:0.12.5 /uv /bin/uv
COPY .python-version pyproject.toml uv.lock ./
RUN uv sync --locked --no-dev --no-install-project --no-cache --no-python-downloads

FROM base

COPY --from=dependencies /app/.venv ./.venv
COPY app/ ./app/

EXPOSE 8080
CMD ["/bin/sh", "-c", "exec /app/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8080}\""]
