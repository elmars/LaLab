"""Who is asking? The reverse proxy knows, and proves with a shared secret that it is the proxy."""

import secrets
from typing import Annotated

from fastapi import Depends, HTTPException, Request

from .db import Connection

PROXY_SECRET_HEADER = "X-LaLab-Proxy-Secret"  # noqa: S105 - the name, not the value
MAX_USERNAME = 150


def trusted_username(request: Request) -> str:
    settings = request.app.state.settings
    expected = settings.proxy_secret.get_secret_value()
    given = request.headers.get(PROXY_SECRET_HEADER, "")
    username = request.headers.get(settings.user_header, "").strip()
    trusted = secrets.compare_digest(given.encode(), expected.encode())
    if not trusted or not 0 < len(username) <= MAX_USERNAME:
        raise HTTPException(401, "not signed in")
    return username


def may_record(request: Request) -> bool:
    """Whoever runs the server can keep the voices of some people at home, for example of children."""
    settings = request.app.state.settings
    groups = request.headers.get(settings.groups_header, "").split("|")
    return settings.no_recording_group not in (g.strip() for g in groups)


Username = Annotated[str, Depends(trusted_username)]


def user_id(conn: Connection, username: str) -> int:
    conn.execute("INSERT INTO users (username) VALUES (%s) ON CONFLICT DO NOTHING", (username,))
    row = conn.execute("SELECT id FROM users WHERE username = %s", (username,)).fetchone()
    if row is None:
        raise LookupError("user vanished")
    return row["id"]
