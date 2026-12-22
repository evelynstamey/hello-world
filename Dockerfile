# One Python Silo per image, holding only what that Silo needs: SILO names its uv project.
FROM ghcr.io/astral-sh/uv:0.8.4 AS uv

FROM python:3.13-slim AS build
COPY --from=uv /uv /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /build
COPY . .
ARG SILO
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable --package "$SILO"

FROM python:3.13-slim
COPY --from=build /build/.venv /build/.venv
ENV PATH="/build/.venv/bin:$PATH" PYTHONUNBUFFERED=1
# The volume mounted at /site copies this owner, so the Publisher can write to it.
RUN useradd --uid 10001 silo && install -d -o silo /site
USER silo
