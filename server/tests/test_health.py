import psycopg
import pytest
from fastapi.testclient import TestClient
from pydantic import SecretStr, ValidationError

from lalab.app import create_app
from lalab.config import Settings
from lalab.db import Database


def test_health_ok(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json() == {"status": "ok", "db": True}


def test_health_without_database(settings):
    nowhere = SecretStr("postgresql://test:test@127.0.0.1:1/x")
    broken = settings.model_copy(update={"database_url": nowhere})
    with TestClient(create_app(broken)) as client:
        r = client.get("/health")
    assert r.status_code == 503
    assert r.json() == {"status": "error", "db": False}


def test_migrations_run_twice_without_harm(database_url):
    for _ in range(2):
        with Database(database_url) as db:
            db.migrate()
    with psycopg.connect(database_url) as conn:
        assert conn.execute("SELECT count(*) FROM users").fetchone() == (0,)


def test_refuses_to_start_without_proxy_secret(monkeypatch, database_url):
    monkeypatch.delenv("LALAB_PROXY_SECRET", raising=False)
    with pytest.raises(ValidationError):
        Settings(_env_file=None, database_url=database_url)


def test_settings_do_not_leak_secrets(settings):
    assert "test-proxy-secret" not in repr(settings)
    assert "test:test" not in repr(settings)


def test_security_headers(client):
    headers = client.get("/health").headers
    assert "default-src 'self'" in headers["content-security-policy"]
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "no-referrer"
    assert "microphone=(self)" in headers["permissions-policy"]


def test_no_public_api_docs(client):
    for path in ("/docs", "/redoc", "/openapi.json"):
        assert client.get(path).status_code == 404
