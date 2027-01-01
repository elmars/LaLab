"""The week of two people: what they reach together, how the duels went, and what is at stake."""

from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException

from ..db import Connection
from .pairs import Pair
from .rules import ANSWERS_FOR_A_DAY, DAYS, WORDS, goal_share, role

SIX_DAYS = timedelta(days=6)


def goal(conn: Connection, person: int, pair: Pair, pack: str, monday: date) -> dict[str, Any]:
    both = {"users": [person, pair.partner], "pack": pack, "first": monday, "last": monday + SIX_DAYS}
    days = {
        r["user_id"]: r["n"]
        for r in conn.execute(
            """SELECT user_id, count(*) AS n FROM (
                 SELECT user_id FROM answers
                 WHERE user_id = ANY(%(users)s) AND pack = %(pack)s
                   AND learning_day BETWEEN %(first)s AND %(last)s
                 GROUP BY user_id, learning_day HAVING count(*) >= %(enough)s) AS days
               GROUP BY user_id""",
            both | {"enough": ANSWERS_FOR_A_DAY},
        )
    }
    # A word sticks if it is still there on a later day than the one on which it was new.
    words = {
        r["user_id"]: r["n"]
        for r in conn.execute(
            """SELECT user_id, count(DISTINCT item_id) AS n FROM answers JOIN (
                 SELECT user_id, item_id, min(introduced_on) AS met FROM item_state
                 WHERE user_id = ANY(%(users)s) AND pack = %(pack)s AND kind = 'word'
                 GROUP BY user_id, item_id) AS words USING (user_id, item_id)
               WHERE pack = %(pack)s AND kind = 'word' AND outcome = 'correct'
                 AND learning_day BETWEEN %(first)s AND %(last)s AND learning_day > met
               GROUP BY user_id""",
            both,
        )
    }
    parts = {
        "days": DAYS.both(days.get(person, 0), days.get(pair.partner, 0)),
        "words": WORDS.both(words.get(person, 0), words.get(pair.partner, 0)),
    }
    return {**parts, "share": goal_share(*parts.values())}


def score(conn: Connection, person: int, pair: Pair, monday: date) -> dict[str, int]:
    """Duels won, and how many there were: a draw counts for nobody."""
    row = conn.execute(
        """SELECT count(*) FILTER (WHERE winner = %s) AS mine, count(*) FILTER (WHERE winner = %s) AS theirs,
                  count(*) AS duels
           FROM duels WHERE pair_id = %s AND status = 'finished' AND finished_on BETWEEN %s AND %s""",
        (person, pair.partner, pair.id, monday, monday + SIX_DAYS),
    ).fetchone()
    return dict(row or {})


def stake(conn: Connection, person: int, pair: Pair, monday: date) -> dict[str, Any] | None:
    row = conn.execute("SELECT * FROM stakes WHERE pair_id = %s AND week = %s", (pair.id, monday)).fetchone()
    return row and {
        "proposal": str(row["proposal"]),
        "text": row["what"],
        "by": role(person, row["proposed_by"]),
        "agreed": row["agreed_at"] is not None,
    }


def result(conn: Connection, person: int, pair: Pair, monday: date) -> dict[str, Any] | None:
    """How a past week ended. None if nothing happened in it."""
    points, staked = score(conn, person, pair, monday), stake(conn, person, pair, monday)
    what = staked["text"] if staked and staked["agreed"] else None
    if not points["duels"] and what is None:
        return None
    mine, theirs = points["mine"], points["theirs"]
    loser = None if mine == theirs else "me" if mine < theirs else "partner"
    return {"mine": mine, "theirs": theirs, "stake": what, "owes": loser if what else None}


def propose(conn: Connection, person: int, pair: Pair, monday: date, text: str) -> None:
    """Needs a locked pair."""
    current = stake(conn, person, pair, monday)
    if current and current["by"] == "me" and current["text"] == text:
        return  # sent twice, and the other one may have read it already
    if current and current["agreed"]:
        raise HTTPException(409, "already agreed")
    conn.execute(
        """INSERT INTO stakes (pair_id, week, proposal, proposed_by, what) VALUES (%s, %s, %s, %s, %s)
           ON CONFLICT (pair_id, week) DO UPDATE
           SET (proposal, proposed_by, what) = (excluded.proposal, excluded.proposed_by, excluded.what)""",
        (pair.id, monday, uuid4(), person, text),
    )


def agree(conn: Connection, person: int, pair: Pair, monday: date, proposal: UUID, now: datetime) -> None:
    """Needs a locked pair."""
    current = stake(conn, person, pair, monday)
    if current is None or current["proposal"] != str(proposal):
        raise HTTPException(409, "the proposal has changed")
    if current["by"] == "me":
        raise HTTPException(409, "the other one has to agree")
    conn.execute(
        "UPDATE stakes SET agreed_at = coalesce(agreed_at, %s) WHERE pair_id = %s AND week = %s",
        (now, pair.id, monday),
    )
