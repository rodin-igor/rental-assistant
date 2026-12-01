FROM python:3.13-slim

WORKDIR /app

COPY .python-version pyproject.toml uv.lock ./
RUN --mount=from=ghcr.io/astral-sh/uv:0.12.5,source=/uv,target=/bin/uv \
    uv sync --locked --no-dev --no-install-project --no-cache --no-python-downloads

COPY app/ ./app/

EXPOSE 8080
CMD ["/bin/sh", "-c", "exec /app/.venv/bin/uvicorn app.main:app --host 0.0.0.0 --port \"${PORT:-8080}\""]
