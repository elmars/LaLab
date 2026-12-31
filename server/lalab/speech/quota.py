"""A hard limit on the recordings sent each month, so that no mistake can become expensive."""

from datetime import datetime

from ..db import Connection


def reserve(conn: Connection, seconds: float, limit: float, now: datetime) -> bool:
    """Counts the seconds, unless they would exceed the limit."""
    if seconds > limit:
        return False
    row = conn.execute(
        """INSERT INTO speech_usage AS used (month, seconds) 
           VALUES (date_trunc('month', %s::timestamptz, 'UTC'), %s)
           ON CONFLICT (month) DO UPDATE SET seconds = used.seconds + excluded.seconds
           WHERE used.seconds + excluded.seconds <= %s RETURNING seconds""",
        (now, seconds, limit),
    ).fetchone()
    return row is not None
