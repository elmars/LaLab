"""Who learns with whom. Nothing of the other person is visible before both have agreed."""

from dataclasses import dataclass
from datetime import datetime

from fastapi import HTTPException

from ..db import Connection

PEOPLE_SHOWN = 100
_PAIR = """SELECT p.id, u.id AS partner, u.username FROM pair_members mine
           JOIN pairs p ON p.id = mine.pair_id
           JOIN users u ON u.id = CASE p.inviter WHEN mine.user_id THEN p.invitee ELSE p.inviter END
           WHERE mine.pack = %s AND mine.user_id = %s"""


@dataclass(frozen=True, slots=True)
class Pair:
    id: int
    partner: int
    partner_name: str


def find_pair(conn: Connection, person: int, pack: str, *, lock: bool = False) -> Pair | None:
    row = conn.execute(_PAIR + " FOR UPDATE OF p" if lock else _PAIR, (pack, person)).fetchone()
    return Pair(row["id"], row["partner"], row["username"]) if row else None


def locked_pair(conn: Connection, person: int, pack: str) -> Pair:
    """For changes: until they are saved, the connection cannot end and the partner has to wait."""
    pair = find_pair(conn, person, pack, lock=True)
    if pair is None:
        raise HTTPException(409, "not connected")
    return pair


def invite(conn: Connection, person: int, pack: str, username: str, now: datetime) -> None:
    other = _person(conn, username)
    if other == person:
        raise HTTPException(422, "that is you")
    _lock(conn, person, other)
    if _are_together(conn, person, other, pack):
        return
    if _is_taken(conn, person, pack):
        raise HTTPException(409, "already connected")
    if _is_taken(conn, other, pack):
        # The same reply as for somebody unknown: who is connected is nobody else's business.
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
    if not _is_invited(conn, person, other, pack):
        raise HTTPException(409, "another invitation is still open")


def accept(conn: Connection, person: int, pack: str, username: str, now: datetime) -> None:
    other = _person(conn, username)
    _lock(conn, person, other)
    if _are_together(conn, person, other, pack):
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


def end(conn: Connection, person: int, pack: str, username: str) -> None:
    pair = find_pair(conn, person, pack, lock=True)
    # By name, so that an old page cannot end a newer connection with somebody else.
    if pair and pair.partner_name == username:
        conn.execute("DELETE FROM pairs WHERE id = %s", (pair.id,))


def invitations_to(conn: Connection, person: int, pack: str) -> list[str]:
    rows = conn.execute(
        """SELECT username FROM invitations JOIN users ON users.id = sender
           WHERE pack = %s AND recipient = %s ORDER BY invitations.created_at LIMIT %s""",
        (pack, person, PEOPLE_SHOWN),
    )
    return [r["username"] for r in rows]


def invitation_from(conn: Connection, person: int, pack: str) -> str | None:
    row = conn.execute(
        "SELECT username FROM invitations JOIN users ON users.id = recipient WHERE pack = %s AND sender = %s",
        (pack, person),
    ).fetchone()
    return row["username"] if row else None


def people_to_invite(conn: Connection, person: int, pack: str) -> list[str]:
    rows = conn.execute(
        """SELECT username FROM users WHERE id <> %(me)s
             AND NOT EXISTS (SELECT FROM pair_members WHERE pack = %(pack)s AND user_id = users.id)
             AND NOT EXISTS (SELECT FROM invitations WHERE pack = %(pack)s
                             AND (sender, recipient) IN ((users.id, %(me)s), (%(me)s, users.id)))
           ORDER BY lower(username) LIMIT %(limit)s""",
        {"me": person, "pack": pack, "limit": PEOPLE_SHOWN},
    )
    return [r["username"] for r in rows]


def _person(conn: Connection, username: str) -> int:
    row = conn.execute("SELECT id FROM users WHERE username = %s", (username,)).fetchone()
    if row is None:
        raise HTTPException(404, "nobody to invite")
    return row["id"]


def _lock(conn: Connection, person: int, other: int) -> None:
    """Always in the same order, so that invitations can cross without going unnoticed."""
    conn.execute("SELECT FROM users WHERE id = ANY(%s) ORDER BY id FOR NO KEY UPDATE", ([person, other],))


def _are_together(conn: Connection, person: int, other: int, pack: str) -> bool:
    pair = find_pair(conn, person, pack)
    return pair is not None and pair.partner == other


def _is_taken(conn: Connection, person: int, pack: str) -> bool:
    return find_pair(conn, person, pack) is not None


def _is_invited(conn: Connection, sender: int, recipient: int, pack: str) -> bool:
    row = conn.execute(
        "SELECT FROM invitations WHERE (pack, sender, recipient) = (%s, %s, %s)", (pack, sender, recipient)
    ).fetchone()
    return row is not None


def _connect(conn: Connection, inviter: int, invitee: int, pack: str, now: datetime) -> None:
    row = conn.execute(
        "INSERT INTO pairs (pack, inviter, invitee, connected_at) VALUES (%s, %s, %s, %s) RETURNING id",
        (pack, inviter, invitee, now),
    ).fetchone()
    conn.execute(
        "INSERT INTO pair_members (pack, user_id, pair_id) SELECT %s, unnest(%s::bigint[]), %s",
        (pack, [inviter, invitee], row and row["id"]),
    )
    both = [inviter, invitee]
    conn.execute(
        "DELETE FROM invitations WHERE pack = %s AND (sender = ANY(%s) OR recipient = ANY(%s))",
        (pack, both, both),
    )
