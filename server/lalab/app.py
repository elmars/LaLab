"""Application start-up."""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager

import psycopg
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from psycopg_pool import PoolTimeout

from .config import Settings
from .db import Database

log = logging.getLogger("lalab")

SECURITY_HEADERS = {
    "Content-Security-Policy": (
        "default-src 'self'; img-src 'self' data:; media-src 'self' blob:; object-src 'none'; "
        "base-uri 'none'; form-action 'self'; frame-ancestors 'none'"
    ),
    "X-Content-Type-Options": "nosniff",
    "Referrer-Policy": "no-referrer",
    "Permissions-Policy": "microphone=(self), camera=(), geolocation=()",
}


def create_app(settings: Settings) -> FastAPI:
    db = Database(settings.database_url.get_secret_value())

    @asynccontextmanager
    async def lifespan(_: FastAPI) -> AsyncIterator[None]:
        db.open()
        try:
            db.migrate()
        except (psycopg.Error, PoolTimeout):
            # /health reports the failure, which gets the container restarted.
            log.exception("database not reachable at start-up")
        yield
        db.close()

    app = FastAPI(title="LaLab", lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
    app.state.db = db
    app.state.settings = settings

    @app.middleware("http")
    async def add_security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        return response

    @app.get("/health")
    def health() -> JSONResponse:
        up = db.is_up()
        return JSONResponse({"status": "ok" if up else "error", "db": up}, status_code=200 if up else 503)

    return app


def main() -> FastAPI:
    logging.basicConfig(level=logging.INFO)
    return create_app(Settings())  # pyright: ignore[reportCallIssue]
