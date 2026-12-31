FROM node:22-bookworm-slim AS web
WORKDIR /web
COPY web/package.json web/package-lock.json ./
RUN npm ci --ignore-scripts
COPY web ./
RUN npm run build

# Debian rather than Alpine, because its ffmpeg and Python packages are the better tested ones.
FROM python:3.15-slim-bookworm AS build
COPY --from=ghcr.io/astral-sh/uv:0.11 /uv /bin/uv
WORKDIR /app/server
ENV UV_COMPILE_BYTECODE=1 UV_LINK_MODE=copy UV_PYTHON_DOWNLOADS=never
COPY server/pyproject.toml server/uv.lock ./
RUN uv sync --locked --no-dev --no-install-project
COPY server/lalab ./lalab
RUN uv sync --locked --no-dev --no-editable

FROM python:3.15-slim-bookworm
RUN apt-get update \
    && apt-get install --yes --no-install-recommends ffmpeg \
    && rm -rf /var/lib/apt/lists/* \
    && useradd --uid 10001 --no-create-home --shell /usr/sbin/nologin lalab
COPY --from=build /app/server/.venv /app/server/.venv
COPY --from=web /web/dist /app/web
COPY packs /app/packs
ENV LALAB_WEB_PATH=/app/web
WORKDIR /app
USER 10001
EXPOSE 8000
HEALTHCHECK --interval=30s --timeout=5s --start-period=20s --retries=5 \
    CMD ["/app/server/.venv/bin/python", "-c", "import urllib.request as u; u.urlopen('http://127.0.0.1:8000/health', timeout=4)"]
CMD ["/app/server/.venv/bin/uvicorn", "lalab.app:main", "--factory", "--host", "0.0.0.0", "--port", "8000", "--no-server-header"]
