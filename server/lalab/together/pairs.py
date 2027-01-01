"""Who learns with whom. Nothing of the other person is visible before both have agreed.

Somebody can be connected with several people. Each pair stands for itself: nobody learns
from it whom the other one is connected with besides.
"""

from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException

from ..db import Connection
from .rules import MAX_CONNECTIONS

PEOPLE_SHOWN = 100
# Once both have agreed, they see what the other one is called, and not just a user name.
_PAIRS = """SELECT p.id, u.id AS partner, coalesce(a.value, u.username) AS name, u.recordable FROM pairs p
            JOIN users u ON u.id = CASE p.inviter WHEN %(me)s THEN p.invitee ELSE p.inviter END
            LEFT JOIN about a ON (a.user_id, a.pack, a.key) = (u.id, p.pack, 'name')
            WHERE p.pack = %(pack)s AND %(me)s IN (p.inviter, p.invitee)"""


@dataclass(frozen=True, slots=True)
class Pair:
    id: UUID
    partner: int
    partner_name: str
    partner_speaks: bool


def pairs_of(conn: Connection, person: int, pack: str) -> list[Pair]:
    rows = conn.execute(_PAIRS + " ORDER BY p.connected_at, p.id", {"me": person, "pack": pack})
    return [_pair(r) for r in rows]


def find_pair(conn: Connection, person: int, pack: str, pair_id: UUID, *, lock: bool = False) -> Pair:
    """With `lock`, the connection cannot end and the partner has to wait until changes are saved."""
    query = _PAIRS + " AND p.id = %(id)s"
    row = conn.execute(
        query + " FOR UPDATE OF p" if lock else query, {"me": person, "pack": pack, "id": pair_id}
    ).fetchone()
    if row is None:
        raise HTTPException(404, "no such connection")
    return _pair(row)


def invite(conn: Connection, person: int, pack: str, username: str, now: datetime) -> None:
    other = _person(conn, username)
    if other == person:
        raise HTTPException(422, "that is you")
    _lock(conn, person, other)
    mine = pairs_of(conn, person, pack)
    if any(p.partner == other for p in mine):
        return
    if len(mine) >= MAX_CONNECTIONS:
        raise HTTPException(409, "too many connections")
    if len(pairs_of(conn, other, pack)) >= MAX_CONNECTIONS:
        # The same reply as for somebody unknown: how many others there are is their business.
        raise HTTPException(404, "nobody to invite")
    if _is_invited(conn, other, person, pack):
        # Both have asked, so both agree.
        _connect(conn, other, person, pack, now)
        return
    conn.execute(
        "INSERT INTO invitations (pack, sender, recipient, created_at) VALUES (%s, %s, %s, %s)"
        " ON CONFLICT DO NOTHING",
        (pack, person, other, now),
    )


def accept(conn: Connection, person: int, pack: str, username: str, now: datetime) -> None:
    other = _person(conn, username)
    _lock(conn, person, other)
    if any(p.partner == other for p in pairs_of(conn, person, pack)):
        return
    if not _is_invited(conn, other, person, pack):
        raise HTTPException(404, "no such invitation")
    _connect(conn, other, person, pack, now)


def decline(conn: Connection, person: int, pack: str, username: str) -> None:
    """Takes an invitation away, whichever of the two has sent it."""
    conn.execute(
        """DELETE FROM invitations USING users u
           WHERE pack = %s AND u.username = %s AND (sender, recipient) IN ((%s, u.id), (u.id, %s))""",
        (pack, username, person, person),
    )


def end(conn: Connection, person: int, pack: str, pair_id: UUID) -> None:
    conn.execute(
        "DELETE FROM pairs WHERE id = %s AND pack = %s AND %s IN (inviter, invitee)", (pair_id, pack, person)
    )


def invitations_to(conn: Connection, person: int, pack: str) -> list[str]:
    rows = conn.execute(
        """SELECT username FROM invitations JOIN users ON users.id = sender
           WHERE pack = %s AND recipient = %s ORDER BY invitations.created_at, sender LIMIT %s""",
        (pack, person, PEOPLE_SHOWN),
    )
    return [r["username"] for r in rows]


def invitations_from(conn: Connection, person: int, pack: str) -> list[str]:
    rows = conn.execute(
        """SELECT username FROM invitations JOIN users ON users.id = recipient
           WHERE pack = %s AND sender = %s ORDER BY invitations.created_at, recipient LIMIT %s""",
        (pack, person, PEOPLE_SHOWN),
    )
    return [r["username"] for r in rows]


def people_to_invite(conn: Connection, person: int, pack: str) -> list[str]:
    """Everybody who has opened LaLab, without those who are connected, invited, or have no room left."""
    if len(pairs_of(conn, person, pack)) >= MAX_CONNECTIONS:
        return []
    rows = conn.execute(
        """SELECT username FROM users u WHERE id <> %(me)s
             AND NOT EXISTS (SELECT FROM pairs WHERE pack = %(pack)s
                             AND (inviter, invitee) IN ((u.id, %(me)s), (%(me)s, u.id)))
             AND NOT EXISTS (SELECT FROM invitations WHERE pack = %(pack)s
                             AND (sender, recipient) IN ((u.id, %(me)s), (%(me)s, u.id)))
             AND (SELECT count(*) FROM pairs WHERE pack = %(pack)s AND u.id IN (inviter, invitee)) < %(most)s
           ORDER BY lower(username) LIMIT %(limit)s""",
        {"me": person, "pack": pack, "most": MAX_CONNECTIONS, "limit": PEOPLE_SHOWN},
    )
    return [r["username"] for r in rows]


def remember_recordable(conn: Connection, person: int, recordable: bool) -> None:
    conn.execute(
        "UPDATE users SET recordable = %s WHERE id = %s AND recordable <> %s",
        (recordable, person, recordable),
    )


def _pair(row: dict[str, Any]) -> Pair:
    return Pair(row["id"], row["partner"], row["name"], row["recordable"])


def _person(conn: Connection, username: str) -> int:
    row = conn.execute("SELECT id FROM users WHERE username = %s", (username,)).fetchone()
    if row is None:
        raise HTTPException(404, "nobody to invite")
    return row["id"]


def _lock(conn: Connection, person: int, other: int) -> None:
    """Always in the same order, so that invitations can cross without going unnoticed."""
    conn.execute("SELECT FROM users WHERE id = ANY(%s) ORDER BY id FOR NO KEY UPDATE", ([person, other],))


def _is_invited(conn: Connection, sender: int, recipient: int, pack: str) -> bool:
    row = conn.execute(
        "SELECT FROM invitations WHERE (pack, sender, recipient) = (%s, %s, %s)", (pack, sender, recipient)
    ).fetchone()
    return row is not None


def _connect(conn: Connection, inviter: int, invitee: int, pack: str, now: datetime) -> None:
    conn.execute(
        "INSERT INTO pairs (id, pack, inviter, invitee, connected_at) VALUES (%s, %s, %s, %s, %s)",
        (uuid4(), pack, inviter, invitee, now),
    )
    conn.execute(
        "DELETE FROM invitations WHERE (pack, sender, recipient) = (%s, %s, %s)", (pack, inviter, invitee)
    )
    # Who has no room left cannot accept anything, so nothing may stay open. Everybody
    # with an open invitation can therefore take part in it.
    for person in (inviter, invitee):
        if len(pairs_of(conn, person, pack)) >= MAX_CONNECTIONS:
            conn.execute(
                "DELETE FROM invitations WHERE pack = %s AND %s IN (sender, recipient)", (pack, person)
            )
