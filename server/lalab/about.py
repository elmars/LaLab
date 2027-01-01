"""What people have told LaLab about themselves, by answering questions in the language they learn."""

from collections.abc import Set as AbstractSet
from datetime import datetime, timedelta

from .db import Connection
from .pack import LanguagePack
from .personal import Value

ASK_AGAIN_AFTER = timedelta(days=3)
MAX_PER_SESSION = 2


def known_values(conn: Connection, user_id: int, pack: str) -> dict[str, Value]:
    rows = conn.execute(
        "SELECT key, value, pronoun FROM about WHERE (user_id, pack) = (%s, %s) AND value IS NOT NULL",
        (user_id, pack),
    )
    return {r["key"]: Value(r["value"], r["pronoun"]) for r in rows}


def personal_pack(conn: Connection, user_id: int, pack: LanguagePack) -> LanguagePack:
    return pack.personal(known_values(conn, user_id, pack.meta.id)) if pack.about else pack


def open_questions(
    conn: Connection, user_id: int, pack: LanguagePack, words: AbstractSet[str], now: datetime
) -> list[str]:
    """Questions that somebody can understand by now and has not answered yet."""
    rows = conn.execute(
        """SELECT key FROM about WHERE (user_id, pack) = (%s, %s)
           AND (ask_again IS NULL OR ask_again > %s)""",
        (user_id, pack.meta.id, now),
    )
    settled = {r["key"] for r in rows}
    ready = [q.id for q in pack.about.values() if q.id not in settled and words.issuperset(q.after)]
    return ready[:MAX_PER_SESSION]


def remember(
    conn: Connection,
    user_id: int,
    pack: str,
    key: str,
    value: Value | None,
    now: datetime,
    *,
    later: bool = False,
) -> None:
    """Without a value, somebody has no answer to give. With `later`, they want to be asked again."""
    conn.execute(
        """INSERT INTO about (user_id, pack, key, value, pronoun, ask_again, answered_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s)
           ON CONFLICT (user_id, pack, key) DO UPDATE
           SET (value, pronoun, ask_again, answered_at)
             = (excluded.value, excluded.pronoun, excluded.ask_again, excluded.answered_at)""",
        (
            user_id,
            pack,
            key,
            value and value.text,
            value and value.pronoun,
            now + ASK_AGAIN_AFTER if later else None,
            now,
        ),
    )


def forget(conn: Connection, user_id: int, pack: str, key: str) -> bool:
    return bool(
        conn.execute(
            "DELETE FROM about WHERE (user_id, pack, key) = (%s, %s, %s)", (user_id, pack, key)
        ).rowcount
    )
