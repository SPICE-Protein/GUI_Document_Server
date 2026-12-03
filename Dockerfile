# syntax=docker/dockerfile:1

# The browser interface is static; Node and pnpm are only needed for this
# stage. The runtime image never runs Node.
FROM node:22-bookworm-slim AS frontend
RUN npm install -g pnpm@10
WORKDIR /src
COPY server_front/package.json server_front/pnpm-lock.yaml server_front/pnpm-workspace.yaml ./
RUN pnpm install --frozen-lockfile
COPY server_front/ ./
RUN pnpm build

FROM python:3.13-slim-bookworm AS runtime

LABEL org.opencontainers.image.title="SPICE GUI Document Server" \
      org.opencontainers.image.description="Lab document server for SPICE GUI: libraries, versions, edit leases, threads and boards" \
      org.opencontainers.image.licenses="Apache-2.0"

# tini reaps children and forwards signals. gosu lets the entrypoint fix a
# freshly mounted data disk as root and then drop to 10001. sqlite3 is for
# operator backups and checks from inside the container.
RUN apt-get update \
    && apt-get install -y --no-install-recommends gosu sqlite3 tini \
    && rm -rf /var/lib/apt/lists/*

COPY --from=ghcr.io/astral-sh/uv:0.13.6 /uv /uvx /bin/

ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    UV_COMPILE_BYTECODE=1 \
    UV_LINK_MODE=copy \
    UV_CACHE_DIR=/root/.cache/uv \
    UV_PROJECT_ENVIRONMENT=/opt/venv \
    UV_PYTHON_DOWNLOADS=never \
    PATH=/opt/venv/bin:$PATH \
    HOME=/home/sgds \
    SGDS_DATABASE_URL=sqlite+aiosqlite:////data/sgds.db \
    SGDS_STORAGE_DIR=/data/storage \
    SGDS_FRONTEND_DIR=/app/server_front/build

RUN groupadd --gid 10001 sgds \
    && useradd --uid 10001 --gid 10001 --create-home --home-dir /home/sgds \
       --shell /usr/sbin/nologin sgds \
    && mkdir -p /app/server_front /data \
    && chown 10001:10001 /data

WORKDIR /app

# Resolve the locked dependency set before copying the source, so a code change
# does not reinstall FastAPI and SQLAlchemy.
COPY pyproject.toml uv.lock README.md ./
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-install-project

COPY src ./src
RUN --mount=type=cache,target=/root/.cache/uv \
    uv sync --locked --no-dev --no-editable

# Fail the build, not the first request, if a runtime import or the console
# script is missing.
RUN python -c "import aiosqlite, fastapi, sqlalchemy" \
    && sgds --help >/dev/null

COPY --from=frontend /src/build ./server_front/build
RUN test -f /app/server_front/build/index.html
COPY deploy/docker-entrypoint.sh /usr/local/bin/docker-entrypoint.sh
RUN chmod 755 /usr/local/bin/docker-entrypoint.sh

EXPOSE 8000
STOPSIGNAL SIGTERM

HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=3 \
    CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:8000/api/server', timeout=3)"

# The entrypoint starts as root only to fix ownership of a fresh persistent
# volume, creates the schema, then execs the server as 10001. `docker run
# --user 10001` skips the ownership step.
ENTRYPOINT ["/usr/bin/tini", "--", "/usr/local/bin/docker-entrypoint.sh"]
CMD ["sgds", "serve", "--host", "0.0.0.0", "--port", "8000"]
