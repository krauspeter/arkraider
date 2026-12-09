# syntax=docker/dockerfile:1
# Small runtime image (REQ-154, REQ-158): dependencies are installed with uv in a build
# stage; the final image only contains Python and the virtual environment.

FROM python:3.13-slim AS build
COPY --from=ghcr.io/astral-sh/uv:0.10.12 /uv /bin/uv
ENV UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_PYTHON_DOWNLOADS=never
WORKDIR /app

# Dependencies first: this layer is cached as long as the lock file does not change.
COPY pyproject.toml uv.lock ./
RUN uv sync --frozen --no-dev --no-install-project

COPY README.md LICENSE ./
COPY src ./src
RUN uv sync --frozen --no-dev --no-editable


FROM python:3.13-slim
RUN useradd --create-home --uid 10001 arkraider \
    && mkdir -p /app/data/backups \
    && chown -R arkraider:arkraider /app/data
COPY --from=build /app/.venv /app/.venv
WORKDIR /app
# Container defaults (REQ-149, REQ-158): JSON logs, data in the /app/data volume and the
# health endpoint on all container interfaces - Compose publishes it on the LAN only (REQ-182).
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1 \
    ARKRAIDER_DATA_DIR=/app/data \
    ARKRAIDER_WATCHLIST_PATH=/app/watchlist.yaml \
    ARKRAIDER_LOG_FORMAT=json \
    ARKRAIDER_HEALTH_HOST=0.0.0.0 \
    ARKRAIDER_HEALTH_PORT=8080
EXPOSE 8080
USER arkraider
ENTRYPOINT ["arkraider"]
CMD ["--help"]
