# One Python package per image, holding only what it needs: PACKAGE names its uv project.
# In production the Publisher's image also holds the tool that uploads the Greeting.
FROM ghcr.io/astral-sh/uv:0.8.4 AS uv

FROM python:3.13-slim AS build
COPY --from=uv /uv /bin/
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
WORKDIR /build
COPY . .
ARG PACKAGE
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable --package "$PACKAGE"

FROM python:3.13-slim AS package
COPY --from=build /build/.venv /build/.venv
ENV PATH="/build/.venv/bin:$PATH" PYTHONUNBUFFERED=1
# The volume mounted at /site copies this owner, so the Publisher can write to it.
RUN useradd --uid 10001 app && install -d -o app /site
USER app

FROM node:25-slim AS wrangler
WORKDIR /wrangler
COPY publisher/wrangler/package.json publisher/wrangler/package-lock.json ./
RUN --mount=type=cache,target=/root/.npm npm ci --ignore-scripts

FROM package AS publisher-with-wrangler
USER root
# Node needs libatomic1, which the Python image lacks.
RUN apt-get update && apt-get install -y --no-install-recommends libatomic1 && rm -rf /var/lib/apt/lists/*
USER app
COPY --from=wrangler /usr/local/bin/node /usr/local/bin/
COPY --from=wrangler /wrangler /wrangler
ENV PATH="/wrangler/node_modules/.bin:$PATH"

# QA draws each Letter to look at it, and the Python image has no fonts.
FROM package AS qa
USER root
RUN apt-get update && apt-get install -y --no-install-recommends fonts-dejavu-core && rm -rf /var/lib/apt/lists/*
USER app

# The default, so it must stay last.
FROM package
