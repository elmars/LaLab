"""What one person gets to see about learning together."""

from datetime import date, datetime, timedelta
from typing import Any

from ..db import Connection
from ..pack import LanguagePack
from ..session import Speech
from ..study import reported_exercises
from . import duels, pairs, week
from .rules import FINISHED_SHOWN, Kind, week_of


def waiting(
    conn: Connection, person: int, pack: str, now: datetime, today: date, can_speak: bool
) -> dict[str, str] | None:
    """The one thing worth mentioning on the home page, and whom it is about."""
    pair = pairs.find_pair(conn, person, pack)
    if pair is None:
        senders = pairs.invitations_to(conn, person, pack)
        return {"what": "invitation", "name": senders[0]} if senders else None
    open_duels = [
        duels.find_duel(conn, person, pack, duel_id, now)
        for kind, duel_id in duels.open_duels(conn, pair, now).items()
        if kind == "words" or can_speak
    ]
    mine = [d for d in open_duels if not d.done]
    if any(d.challenger == pair.partner for d in mine):
        return {"what": "challenge", "name": pair.partner_name}
    if mine:
        return {"what": "unfinished", "name": pair.partner_name}
    stake = week.stake(conn, person, pair, week_of(today))
    if stake and stake["by"] == "partner" and not stake["agreed"]:
        return {"what": "stake", "name": pair.partner_name}
    return None


def overview(
    conn: Connection, person: int, pack: LanguagePack, speech: Speech, now: datetime, today: date
) -> dict[str, Any]:
    pack_id = pack.meta.id
    pair = pairs.find_pair(conn, person, pack_id)
    if pair is None:
        return {
            "partner": None,
            "invited": pairs.invitation_from(conn, person, pack_id),
            "invitations": pairs.invitations_to(conn, person, pack_id),
            "people": pairs.people_to_invite(conn, person, pack_id),
        }
    shared = duels.shared_words(conn, pair, person, pack)
    hidden = reported_exercises(conn, pack_id)
    running = duels.open_duels(conn, pair, now)

    def public(duel_id: Any) -> dict[str, Any]:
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
        "partner": pair.partner_name,
        "goal": week.goal(conn, person, pair, pack_id, monday),
        "duels": {"words": offer("words"), "voice": offer("voice") if speech.can_speak else None},
        "week": {
            "mine": points["mine"],
            "theirs": points["theirs"],
            "stake": week.stake(conn, person, pair, monday),
        },
        "last_week": week.result(conn, person, pair, monday - timedelta(days=7)),
        "finished": [public(d) for d in duels.closed_duels(conn, pair, now, FINISHED_SHOWN)],
    }
