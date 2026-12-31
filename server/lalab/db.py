"""Database access: connection pool and numbered SQL migrations."""

from collections.abc import Iterator
from contextlib import contextmanager
from importlib import resources
from typing import Self

import psycopg
from psycopg.rows import DictRow, dict_row
from psycopg_pool import ConnectionPool, PoolTimeout

Connection = psycopg.Connection[DictRow]
MIGRATION_LOCK = 7_264_001


class Database:
    def __init__(self, url: str) -> None:
        self._pool: ConnectionPool[Connection] = ConnectionPool(
            url, min_size=0, max_size=8, open=False, timeout=3, kwargs={"row_factory": dict_row}
        )

    def __enter__(self) -> Self:
        self.open()
        return self

    def __exit__(self, *_: object) -> None:
        self.close()

    def open(self) -> None:
        self._pool.open()

    def close(self) -> None:
        self._pool.close()

    @contextmanager
    def transaction(self) -> Iterator[Connection]:
        with self._pool.connection() as conn:
            yield conn

    def is_up(self) -> bool:
        try:
            with self.transaction() as conn:
                conn.execute("SELECT 1")
        except (psycopg.Error, PoolTimeout):
            return False
        return True

    def migrate(self) -> None:
        files = sorted(
            (f for f in resources.files("lalab.migrations").iterdir() if f.name.endswith(".sql")),
            key=lambda f: f.name,
        )
        with self.transaction() as conn:
            conn.execute("SELECT pg_advisory_xact_lock(%s)", (MIGRATION_LOCK,))
            conn.execute("CREATE TABLE IF NOT EXISTS schema_migrations (name text PRIMARY KEY)")
            done = {row["name"] for row in conn.execute("SELECT name FROM schema_migrations")}
            for file in files:
                if file.name not in done:
                    conn.execute(file.read_text(encoding="utf-8").encode())
                    conn.execute("INSERT INTO schema_migrations VALUES (%s)", (file.name,))
