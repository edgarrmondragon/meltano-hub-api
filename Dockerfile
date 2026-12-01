# syntax=docker/dockerfile:1.9
# Layout based on https://hynek.me/articles/docker-uv/
ARG PYTHON_VERSION=3.15

FROM python:${PYTHON_VERSION}-slim-trixie AS build
ARG PYTHON_VERSION

SHELL ["sh", "-exc"]

COPY --from=ghcr.io/astral-sh/uv:0.13.10 /uv /usr/local/bin/uv

# - Silence uv complaining about not being able to use hard links,
# - tell uv to byte-compile packages for faster application startups,
# - prevent uv from accidentally downloading isolated Python builds,
# - fail if the lock file is out of date with pyproject.toml,
# - skip development dependencies,
# - install the project as a regular (non-editable) package,
# - pick the image's Python,
# - and finally declare `/app` as the target for `uv sync`.
ENV UV_LINK_MODE=copy \
    UV_COMPILE_BYTECODE=1 \
    UV_PYTHON_DOWNLOADS=never \
    UV_LOCKED=1 \
    UV_NO_DEV=1 \
    UV_NO_EDITABLE=1 \
    UV_PYTHON=/usr/local/bin/python${PYTHON_VERSION} \
    UV_PROJECT_ENVIRONMENT=/app

# Synchronize dependencies without the application itself. This layer is cached
# until uv.lock or pyproject.toml change.
RUN --mount=type=cache,target=/root/.cache \
    --mount=type=bind,source=uv.lock,target=uv.lock \
    --mount=type=bind,source=pyproject.toml,target=pyproject.toml \
    uv sync --no-install-project

# Now install the application itself.
COPY . /src
WORKDIR /src
RUN --mount=type=cache,target=/root/.cache \
    uv sync

# Build the plugins database in a separate stage, so the build-only
# dependencies don't end up in the final virtual environment.
FROM build AS database

RUN --mount=type=cache,target=/root/.cache \
    uv sync --group build

ARG HUB_REF=main
RUN --mount=type=cache,target=/root/.cache \
    DB_PATH=/src/plugins.db uv run --no-sync python -I build.py --git-ref $HUB_REF --exit-zero

FROM python:${PYTHON_VERSION}-slim-trixie

SHELL ["sh", "-exc"]

# Run as a dedicated, unprivileged user
RUN useradd --system --no-log-init --home-dir /app app

STOPSIGNAL SIGINT

# Copy the pre-built `/app` directory (the virtual environment) and the plugins
# database, readable by the unprivileged user
COPY --from=build --chown=app:app /app /app
COPY --from=database --chmod=0444 /src/plugins.db /app/plugins.db

ENV DB_PATH="/app/plugins.db" \
    PATH="/app/bin:$PATH" \
    GRANIAN_HOST='0.0.0.0' \
    GRANIAN_INTERFACE=asgi \
    GRANIAN_LOG_ACCESS_ENABLED=1

USER app
WORKDIR /app

# Smoke test that the application can, in fact, be imported
RUN <<EOT
python -V
python -Im site
python -Ic 'import hub_api.main'
EOT

# Run the FastAPI application by default
CMD ["granian", "hub_api.main:app"]
