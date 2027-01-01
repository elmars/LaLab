"""What somebody has done today: time, answers and new words."""

from datetime import date
from typing import Any
from uuid import UUID

from .db import Connection

MAX_VISIT = 24 * 60 * 60


def record_time(conn: Connection, user_id: int, visit: UUID, day: date, total: int) -> None:
    """Takes the running total of a visit, so that the same report may arrive twice."""
    conn.execute(
        """INSERT INTO study_time AS known (visit, learning_day, user_id, seconds)
           SELECT %(visit)s, %(day)s, %(user)s, greatest(0, %(total)s - coalesce(sum(seconds), 0))
           FROM study_time WHERE visit = %(visit)s AND learning_day < %(day)s
           ON CONFLICT (visit, learning_day) DO UPDATE SET seconds = greatest(known.seconds, excluded.seconds)
           WHERE known.user_id = excluded.user_id""",
        {"visit": visit, "day": day, "user": user_id, "total": total},
    )


def seconds_on(conn: Connection, user_id: int, day: date) -> int:
    row = conn.execute(
        "SELECT coalesce(sum(seconds), 0) AS total FROM study_time WHERE user_id = %s AND learning_day = %s",
        (user_id, day),
    ).fetchone()
    return int(row["total"]) if row else 0


def summary(conn: Connection, user_id: int, pack: str, day: date) -> dict[str, Any]:
    row = conn.execute(
        """SELECT
             (SELECT count(*) FROM answers
              WHERE user_id = %(user)s AND pack = %(pack)s AND learning_day = %(day)s) AS answers,
             (SELECT count(*) FROM answers
              WHERE user_id = %(user)s AND pack = %(pack)s AND learning_day = %(day)s
                AND outcome <> 'wrong') AS solved,
             (SELECT count(*) FROM (
                SELECT item_id FROM item_state WHERE user_id = %(user)s AND pack = %(pack)s AND kind = 'word'
                GROUP BY item_id HAVING min(introduced_on) = %(day)s) AS fresh) AS new_words""",
        {"user": user_id, "pack": pack, "day": day},
    ).fetchone()
    return {"seconds": seconds_on(conn, user_id, day), **(row or {})}


def reported_exercises(conn: Connection, pack: str) -> set[str]:
    """Exercises with a mistake in them. Nobody gets these any more."""
    rows = conn.execute(
        "SELECT DISTINCT exercise_id FROM reports WHERE pack = %s AND kind = 'content'", (pack,)
    )
    return {r["exercise_id"] for r in rows}
