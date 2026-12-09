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
RUN useradd --create-home --uid 10001 arkraider
COPY --from=build /app/.venv /app/.venv
ENV PATH="/app/.venv/bin:$PATH" \
    PYTHONUNBUFFERED=1
USER arkraider
ENTRYPOINT ["arkraider"]
CMD ["--help"]
