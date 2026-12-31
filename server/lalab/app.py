"""Application start-up."""

import logging
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime

import psycopg
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from psycopg_pool import PoolTimeout

from .api import router
from .clock import Clock
from .config import Settings
from .db import Database
from .pack import load_pack

log = logging.getLogger("lalab")

MAX_BODY_BYTES = 64 * 1024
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
    app.state.pack = load_pack(settings.pack_path)
    app.state.clock = Clock(settings.timezone, settings.day_start_hour)
    app.state.now = lambda: datetime.now(UTC)
    app.include_router(router)

    @app.middleware("http")
    async def add_security_headers(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        response = _refuse(request) or await call_next(request)
        response.headers.update(SECURITY_HEADERS)
        response.headers.setdefault("Cache-Control", _caching(request.url.path, response.status_code))
        return response

    @app.get("/health")
    def health() -> JSONResponse:
        up = db.is_up()
        return JSONResponse({"status": "ok" if up else "error", "db": up}, status_code=200 if up else 503)

    if settings.web_path:
        app.mount("/", StaticFiles(directory=settings.web_path, html=True))
    return app


def _caching(path: str, status: int) -> str:
    if path.startswith("/api"):
        return "no-store"
    # File names below /assets contain a hash of their content.
    if path.startswith("/assets/") and status == 200:
        return "public, max-age=31536000, immutable"
    return "no-cache"


def _refuse(request: Request) -> Response | None:
    """Turns away requests that no page of LaLab would ever send."""
    # A link from elsewhere may open the page, but nothing may act through it.
    site = request.headers.get("sec-fetch-site", "same-origin")
    if request.url.path.startswith("/api") and site not in ("same-origin", "none"):
        return JSONResponse({"detail": "cross-site request"}, status_code=403)
    if request.method in ("POST", "PUT", "PATCH"):
        length = request.headers.get("content-length", "")
        if not length.isdigit():
            return JSONResponse({"detail": "length required"}, status_code=411)
        if int(length) > MAX_BODY_BYTES:
            return JSONResponse({"detail": "too large"}, status_code=413)
    return None


def main() -> FastAPI:
    logging.basicConfig(level=logging.INFO)
    return create_app(Settings())  # pyright: ignore[reportCallIssue]
