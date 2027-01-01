"""Duels: both get the same, each plays alone, and the result is shown once both are done."""

import random
from collections.abc import Iterable
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import date, datetime
from typing import Any
from uuid import UUID, uuid4

from fastapi import HTTPException
from psycopg.types.json import Jsonb

from ..db import Connection
from ..exercises import Exercise
from ..grading import grade_text
from ..pack import LanguagePack
from ..session import Speech, word_exercise
from ..speaking import voice_path
from ..speech.voices import Take
from .pairs import Pair
from .rules import DUEL_LASTS, MAX_TASKS, MIN_SHARED_WORDS, RECENT_WORDS, VOICE_TRIES, Kind, role, winner

SKILLS = ("read", "write", "hear")


@dataclass(frozen=True, slots=True)
class Duel:
    id: UUID
    pair_id: UUID
    person: int
    kind: Kind
    status: str
    challenger: int
    winner: int | None
    tasks: list[dict[str, Any]]
    expires_at: datetime
    # Of both players, by their id. A score is there once somebody is done.
    scores: dict[int, int | None]
    # Of this person only.
    points: list[int]

    @property
    def done(self) -> bool:
        return self.scores[self.person] is not None

    @property
    def size(self) -> int:
        return len(self.tasks) if self.kind == "words" else VOICE_TRIES

    @property
    def score(self) -> int | None:
        """What this person has so far."""
        if not self.points:
            return None
        return sum(self.points) if self.kind == "words" else max(self.points)

    def must_be_open(self) -> None:
        if self.status != "open" or self.done:
            raise HTTPException(409, "this duel is over")

    def public(self) -> dict[str, Any]:
        theirs = next(s for p, s in self.scores.items() if p != self.person)
        return {
            "id": str(self.id),
            "kind": self.kind,
            "status": self.status,
            "challenger": role(self.person, self.challenger),
            "expires_at": self.expires_at.isoformat(),
            "done": self.done,
            "played": len(self.points),
            "size": self.size,
            "score": self.score,
            # Whether, but not how well.
            "partner_done": theirs is not None,
            "result": {
                "mine": self.scores[self.person],
                "theirs": theirs,
                "winner": role(self.person, self.winner),
            }
            if self.status == "finished"
            else None,
            "word": self.tasks[0]["text"] if self.kind == "voice" else None,
            # Whether there is something to hear or to say, which is no good while others sleep.
            "aloud": self.kind == "voice" or any(t["skill"] == "hear" for t in self.tasks),
        }

    def to_play(self) -> dict[str, Any]:
        """Everything needed to play, or to go on after the page was closed."""
        if self.kind == "words":
            return {"tasks": [Exercise.from_dict(t).public() for t in self.tasks]}
        task = self.tasks[0]
        return {"meaning": task["meaning"], "audio": voice_path(Take("word", task["word"]))}


# --- choosing what to play ------------------------------------------------------------------------


def shared_words(conn: Connection, pair: Pair, person: int, pack: LanguagePack) -> list[str]:
    """Words that both have got right at least once, in the order in which they are taught."""
    rows = conn.execute(
        """SELECT item_id FROM item_state
           WHERE user_id = ANY(%s) AND pack = %s AND kind = 'word' AND ever_correct
           GROUP BY item_id HAVING count(DISTINCT user_id) = 2""",
        ([person, pair.partner], pack.meta.id),
    )
    known = {r["item_id"] for r in rows}
    return [w for w in pack.words if w in known]


def _skills(pack: LanguagePack, word: str, hidden: AbstractSet[str], speech: Speech) -> list[str]:
    return [
        s
        for s in SKILLS
        if f"word:{word}:{s}" not in hidden and (s != "hear" or speech.sound(pack.words[word], None))
    ]


def playable(
    kind: Kind, pack: LanguagePack, shared: Iterable[str], hidden: AbstractSet[str], speech: Speech
) -> list[str]:
    if kind == "voice":
        return [w for w in shared if f"word:{w}:say" not in hidden]
    return [w for w in shared if _skills(pack, w, hidden, speech)]


def missing_words(kind: Kind, words: list[str]) -> int:
    return max(0, (MIN_SHARED_WORDS if kind == "words" else 1) - len(words))


def word_tasks(
    pack: LanguagePack, words: list[str], hidden: AbstractSet[str], speech: Speech, rng: random.Random
) -> list[dict[str, Any]]:
    """Each word once, because one task could give away the answer to another about the same word."""
    tasks: list[Exercise] = []
    for word in rng.sample(words, min(MAX_TASKS, len(words))):
        skills = _skills(pack, word, hidden, speech)
        used = [t.skill for t in tasks]
        skill = min(skills, key=lambda s: (used.count(s), rng.random()))
        tasks.append(word_exercise(pack, pack.words[word], skill, rng, speech))
    return [t.to_dict() for t in tasks]


def voice_task(
    conn: Connection, pair: Pair, pack: LanguagePack, words: list[str], rng: random.Random
) -> list[dict[str, Any]]:
    rows = conn.execute(
        """SELECT tasks->0->>'word' AS word FROM duels WHERE pair_id = %s AND kind = 'voice'
           ORDER BY created_at DESC LIMIT %s""",
        (pair.id, RECENT_WORDS),
    )
    recent = [w for w in dict.fromkeys(r["word"] for r in rows) if w in words]
    # With very few words in common, the one used longest ago has to do.
    blocked = recent[: len(words) - 1]
    word = pack.words[rng.choice([w for w in words if w not in blocked])]
    return [{"word": word.id, "text": word.shown, "meaning": word.meanings[0]}]


# --- the course of a duel -------------------------------------------------------------------------


def start(
    conn: Connection,
    pair: Pair,
    person: int,
    kind: Kind,
    pack: LanguagePack,
    hidden: AbstractSet[str],
    speech: Speech,
    now: datetime,
) -> UUID:
    """Needs a locked pair. If a duel of this kind is open already, that one is meant."""
    conn.execute(
        "UPDATE duels SET status = 'expired' WHERE pair_id = %s AND status = 'open' AND expires_at <= %s",
        (pair.id, now),
    )
    row = conn.execute(
        "SELECT id FROM duels WHERE pair_id = %s AND kind = %s AND status = 'open'", (pair.id, kind)
    ).fetchone()
    if row:
        return row["id"]
    words = playable(kind, pack, shared_words(conn, pair, person, pack), hidden, speech)
    if missing_words(kind, words):
        raise HTTPException(409, "not enough words in common")
    rng = random.Random()  # noqa: S311 - shuffling, not security
    if kind == "words":
        tasks = word_tasks(pack, words, hidden, speech, rng)
    else:
        tasks = voice_task(conn, pair, pack, words, rng)
    duel = uuid4()
    conn.execute(
        """INSERT INTO duels (id, pair_id, kind, challenger, tasks, created_at, expires_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s)""",
        (duel, pair.id, kind, person, Jsonb(tasks), now, now + DUEL_LASTS),
    )
    conn.execute(
        "INSERT INTO duel_players (duel_id, user_id) SELECT %s, unnest(%s::bigint[])",
        (duel, [person, pair.partner]),
    )
    return duel


_DUEL = """SELECT d.* FROM duels d JOIN pairs p ON p.id = d.pair_id
           WHERE d.id = %s AND p.pack = %s AND %s IN (p.inviter, p.invitee)"""


def find_duel(
    conn: Connection, person: int, pack: str, duel_id: UUID, now: datetime, *, lock: bool = False
) -> Duel:
    row = conn.execute(_DUEL + " FOR UPDATE OF d" if lock else _DUEL, (duel_id, pack, person)).fetchone()
    if row is None:
        raise HTTPException(404, "no such duel")
    players = conn.execute("SELECT user_id, score FROM duel_players WHERE duel_id = %s", (duel_id,))
    scores = {r["user_id"]: r["score"] for r in players}
    points = conn.execute(
        "SELECT points FROM duel_answers WHERE duel_id = %s AND user_id = %s ORDER BY number",
        (duel_id, person),
    )
    return Duel(
        id=duel_id,
        pair_id=row["pair_id"],
        person=person,
        kind=row["kind"],
        status="expired" if row["status"] == "open" and row["expires_at"] <= now else row["status"],
        challenger=row["challenger"],
        winner=row["winner"],
        tasks=row["tasks"],
        expires_at=row["expires_at"],
        scores=scores,
        points=[r["points"] for r in points],
    )


def open_duels(conn: Connection, pair: Pair, now: datetime) -> dict[str, UUID]:
    rows = conn.execute(
        "SELECT id, kind FROM duels WHERE pair_id = %s AND status = 'open' AND expires_at > %s",
        (pair.id, now),
    )
    return {r["kind"]: r["id"] for r in rows}


def closed_duels(conn: Connection, pair: Pair, now: datetime, limit: int) -> list[UUID]:
    """The last ones that have ended, one way or the other."""
    rows = conn.execute(
        """SELECT id FROM duels WHERE pair_id = %s AND (status <> 'open' OR expires_at <= %s)
           ORDER BY coalesce(finished_at, expires_at) DESC LIMIT %s""",
        (pair.id, now, limit),
    )
    return [r["id"] for r in rows]


def earlier_reply(
    conn: Connection, duel: Duel, answer_id: UUID, number: int | None = None
) -> dict[str, Any] | None:
    """The reply to an answer that has arrived before."""
    row = conn.execute(
        """SELECT number, response FROM duel_answers
           WHERE duel_id = %s AND user_id = %s AND answer_id = %s""",
        (duel.id, duel.person, answer_id),
    ).fetchone()
    if row and number is not None and row["number"] != number:
        raise HTTPException(409, "answer id already used")
    return row["response"] if row else None


def answer_task(
    conn: Connection, duel: Duel, number: int, answer_id: UUID, text: str, now: datetime, today: date
) -> dict[str, Any]:
    """Needs a locked duel."""
    if duel.kind != "words":
        raise HTTPException(422, "nothing to write here")
    if known := earlier_reply(conn, duel, answer_id, number):
        return known
    duel.must_be_open()
    if number != len(duel.points):
        raise HTTPException(409, "another task is next")
    exercise = Exercise.from_dict(duel.tasks[number])
    grade = grade_text(text, exercise)
    solved = grade.result in ("correct", "typo")
    response = {
        "result": grade.result,
        "final": True,
        "message": grade.message,
        "tag": grade.tag,
        "hint_index": None if solved else grade.hint_index,
        "solution": exercise.accept[0],
        "rule": None,
    }
    save_answer(conn, duel, answer_id, int(solved), response)
    if number + 1 == duel.size:
        finish(conn, duel, sum(duel.points) + int(solved), now, today)
    return response


def save_answer(conn: Connection, duel: Duel, answer_id: UUID, points: int, response: dict[str, Any]) -> None:
    conn.execute(
        """INSERT INTO duel_answers (duel_id, user_id, number, answer_id, points, response)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (duel.id, duel.person, len(duel.points), answer_id, points, Jsonb(response)),
    )


def finish(conn: Connection, duel: Duel, score: int, now: datetime, today: date) -> None:
    """This person is done. Needs a locked duel, so that the second of two always sees the first."""
    conn.execute(
        "UPDATE duel_players SET finished_at = %s, score = %s WHERE duel_id = %s AND user_id = %s",
        (now, score, duel.id, duel.person),
    )
    scores = {p: score if p == duel.person else s for p, s in duel.scores.items()}
    final = {p: s for p, s in scores.items() if s is not None}
    if len(final) == len(scores):
        conn.execute(
            """UPDATE duels SET status = 'finished', finished_at = %s, finished_on = %s, winner = %s
               WHERE id = %s""",
            (now, today, winner(duel.kind, final), duel.id),
        )
