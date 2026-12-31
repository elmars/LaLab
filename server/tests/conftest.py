import os
import uuid
from datetime import UTC, datetime

import psycopg
import pytest
from fastapi.testclient import TestClient
from packs import base_pack, write_pack

from lalab.app import create_app
from lalab.config import Settings

DATABASE_URL = os.environ.get("TEST_DATABASE_URL", "postgresql://test:test@127.0.0.1:55432/test")
PROXY_SECRET = "test-proxy-secret"
NOW = datetime(2027, 1, 11, 9, 0, tzinfo=UTC)


@pytest.fixture
def database_url():
    """A schema of its own for each test, dropped afterwards."""
    schema = f"t_{uuid.uuid4().hex}"
    with psycopg.connect(DATABASE_URL, autocommit=True) as admin:
        admin.execute(f'CREATE SCHEMA "{schema}"')
        yield f"{DATABASE_URL}?options=-csearch_path%3D{schema}"
        admin.execute(f'DROP SCHEMA "{schema}" CASCADE')


@pytest.fixture
def pack_path(tmp_path):
    return write_pack(tmp_path / "pack", base_pack())


@pytest.fixture
def settings(database_url, pack_path):
    return Settings(_env_file=None, database_url=database_url, proxy_secret=PROXY_SECRET, pack_path=pack_path)


@pytest.fixture
def client(settings):
    with TestClient(create_app(settings)) as test_client:
        yield test_client
