"""What one person gets to see about learning together."""

from datetime import date, datetime, timedelta
from typing import Any
from uuid import UUID

from ..db import Connection
from ..pack import LanguagePack
from ..session import Speech
from ..study import reported_exercises
from . import duels, pairs, week
from .rules import FINISHED_SHOWN, Kind, week_of


def _waiting_in(
    conn: Connection, person: int, pack: str, pair: pairs.Pair, now: datetime, today: date, can_speak: bool
) -> list[str]:
    """What this person could do for this pair, the most important first."""
    found = [
        duels.find_duel(conn, person, pack, duel_id, now)
        for kind, duel_id in duels.open_duels(conn, pair, now).items()
        if kind == "words" or can_speak
    ]
    mine = [d for d in found if not d.done]
    challenges = ["challenge" for d in mine if d.challenger == pair.partner]
    unfinished = ["unfinished" for d in mine if d.challenger == person]
    stake = week.stake(conn, person, pair, week_of(today))
    proposed = stake and stake["by"] == "partner" and not stake["agreed"]
    return challenges + unfinished + (["stake"] if proposed else [])


def waiting(
    conn: Connection, person: int, pack: str, now: datetime, today: date, can_speak: bool
) -> dict[str, Any] | None:
    """For the home page: the first thing that waits, whom it is about, and how much more there is."""
    everything = [("invitation", name) for name in pairs.invitations_to(conn, person, pack)]
    for pair in pairs.pairs_of(conn, person, pack):
        things = _waiting_in(conn, person, pack, pair, now, today, can_speak)
        everything += [(what, pair.partner_name) for what in things]
    if not everything:
        return None
    order = ("invitation", "challenge", "unfinished", "stake")
    what, name = min(everything, key=lambda e: order.index(e[0]))
    return {"what": what, "name": name, "more": len(everything) - 1}


def people(
    conn: Connection, person: int, pack: str, now: datetime, today: date, can_speak: bool
) -> dict[str, Any]:
    """Everybody this person is connected with, or could be."""
    connected = []
    for pair in pairs.pairs_of(conn, person, pack):
        things = _waiting_in(conn, person, pack, pair, now, today, can_speak)
        connected.append(
            {"id": str(pair.id), "name": pair.partner_name, "waiting": things[0] if things else None}
        )
    return {
        "connected": connected,
        "invitations": pairs.invitations_to(conn, person, pack),
        "invited": pairs.invitations_from(conn, person, pack),
        "people": pairs.people_to_invite(conn, person, pack),
    }


def overview(
    conn: Connection,
    person: int,
    pair: pairs.Pair,
    pack: LanguagePack,
    speech: Speech,
    now: datetime,
    today: date,
) -> dict[str, Any]:
    """The page of one pair."""
    pack_id = pack.meta.id
    shared = duels.shared_words(conn, pair, person, pack)
    hidden = reported_exercises(conn, pack_id)
    running = duels.open_duels(conn, pair, now)

    def public(duel_id: UUID) -> dict[str, Any]:
        return duels.find_duel(conn, person, pack_id, duel_id, now).public()

    def offer(kind: Kind) -> dict[str, Any]:
        words = duels.playable(kind, pack, shared, hidden, speech)
        return {
            "open": public(running[kind]) if kind in running else None,
            "missing_words": duels.missing_words(kind, words),
        }

    monday = week_of(today)
    points = week.score(conn, person, pair, monday)
    return {
        "id": str(pair.id),
        "partner": pair.partner_name,
        "goal": week.goal(conn, person, pair, pack_id, monday),
        "duels": {
            "words": offer("words"),
            "voice": offer("voice") if speech.can_speak and pair.partner_speaks else None,
        },
        "week": {
            "mine": points["mine"],
            "theirs": points["theirs"],
            "stake": week.stake(conn, person, pair, monday),
        },
        "last_week": week.result(conn, person, pair, monday - timedelta(days=7)),
        "finished": [public(d) for d in duels.closed_duels(conn, pair, now, FINISHED_SHOWN)],
    }
