"""Memory states: what somebody has met, and when it should come back."""

from collections.abc import Iterable
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal
from uuid import UUID

from fsrs import Card, Rating, Scheduler
from psycopg.types.json import Jsonb

from .clock import Clock
from .db import Connection
from .exercises import ItemKey

Outcome = Literal["correct", "corrected", "wrong"]
RATINGS = {"correct": Rating.Good, "corrected": Rating.Hard, "wrong": Rating.Again}
RECOGNITION = ("hear", "read")
# Whoever produces a word for its meaning also knows what it means. Asking that as well on the same day
# would only take time from something else. Understanding it by ear is another matter.
COVERED_BY_PRODUCTION = "read"
# No learning steps: they would bring an item back within minutes, but a session repeats
# mistakes itself. The scheduler only decides on which day something returns.
SCHEDULER = Scheduler(desired_retention=0.9, learning_steps=(), relearning_steps=())


@dataclass(frozen=True, slots=True)
class ItemState:
    item: ItemKey
    due: datetime
    introduced_on: date
    ever_correct: bool


@dataclass(frozen=True, slots=True)
class ReviewResult:
    counted: bool
    due: datetime


class Memory:
    """The memory of one person in one language. Runs inside the caller's transaction."""

    def __init__(
        self, conn: Connection, user_id: int, pack_id: str, clock: Clock, *, speech_enabled: bool = False
    ) -> None:
        self.conn = conn
        self.user_id = user_id
        self.pack_id = pack_id
        self.clock = clock
        self._productive = ("write", "say") if speech_enabled else ("write",)

    def introduce(self, item: ItemKey, now: datetime) -> None:
        self.conn.execute(
            """INSERT INTO item_state (user_id, pack, kind, item_id, skill, card, due, introduced_on)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
            (self.user_id, self.pack_id, *item, _dump(Card(due=now)), now, self.clock.learning_day(now)),
        )

    def record_answer(
        self, item: ItemKey, outcome: Outcome, answer_id: UUID, now: datetime, exercise_id: str | None = None
    ) -> ReviewResult:
        key = (self.user_id, self.pack_id, *item)
        row = self.conn.execute(
            """SELECT card, due, last_scheduled_on FROM item_state
               WHERE (user_id, pack, kind, item_id, skill) = (%s, %s, %s, %s, %s) FOR UPDATE""",
            key,
        ).fetchone()
        if row is None:
            raise LookupError(f"{item} has not been introduced")
        day = self.clock.learning_day(now)
        inserted = self.conn.execute(
            """INSERT INTO answers (answer_id, user_id, pack, kind, item_id, skill, exercise_id, outcome,
                                    learning_day, answered_at)
               VALUES (%s, %s, %s, %s, %s, %s, %s, %s, %s, %s) ON CONFLICT DO NOTHING""",
            (answer_id, *key, exercise_id, outcome, day, now),
        ).rowcount
        if not inserted:
            return ReviewResult(counted=False, due=row["due"])
        due = row["due"]
        # A pattern is practised several times a day. Only the first answer shows what was remembered.
        if item.kind != "grammar" or row["last_scheduled_on"] != day:
            card, _ = SCHEDULER.review_card(_load(row["card"]), RATINGS[outcome], now)
            due = card.due
            self.conn.execute(
                """UPDATE item_state SET card = %s, due = %s, last_scheduled_on = %s
                   WHERE (user_id, pack, kind, item_id, skill) = (%s, %s, %s, %s, %s)""",
                (_dump(card), due, day, *key),
            )
        if outcome != "wrong":
            self.conn.execute(
                """UPDATE item_state SET ever_correct = true
                   WHERE (user_id, pack, kind, item_id, skill) = (%s, %s, %s, %s, %s)""",
                key,
            )
            if item.kind == "word" and item.skill in RECOGNITION:
                self._unlock_production(item.id, now)
        if outcome == "correct" and item.kind == "word" and item.skill not in RECOGNITION:
            self._count_as_recognised(item.id, now, day)
        return ReviewResult(counted=True, due=due)

    def _count_as_recognised(self, word_id: str, now: datetime, day: date) -> None:
        """Moves on the easier skill if it was due as well. As it was not asked, this is no answer."""
        key = (self.user_id, self.pack_id, "word", word_id, COVERED_BY_PRODUCTION)
        row = self.conn.execute(
            """SELECT card, due FROM item_state
               WHERE (user_id, pack, kind, item_id, skill) = (%s, %s, %s, %s, %s) FOR UPDATE""",
            key,
        ).fetchone()
        if row is None or self.clock.learning_day(row["due"]) > day:
            return
        card, _ = SCHEDULER.review_card(_load(row["card"]), Rating.Good, now)
        self.conn.execute(
            """UPDATE item_state SET card = %s, due = %s, last_scheduled_on = %s, ever_correct = true
               WHERE (user_id, pack, kind, item_id, skill) = (%s, %s, %s, %s, %s)""",
            (_dump(card), card.due, day, *key),
        )

    def _unlock_production(self, word_id: str, now: datetime) -> None:
        row = self.conn.execute(
            """SELECT bool_and(ever_correct) AS ready FROM item_state
               WHERE (user_id, pack, kind, item_id) = (%s, %s, 'word', %s) AND skill = ANY(%s)""",
            (self.user_id, self.pack_id, word_id, list(RECOGNITION)),
        ).fetchone()
        if row and row["ready"]:
            for skill in self._productive:
                self.introduce(ItemKey("word", word_id, skill), now)

    def catch_up(self, skill: str, word_ids: Iterable[str], now: datetime) -> None:
        """Adds a skill that could not be practised when these words were learnt."""
        self.conn.execute(
            """INSERT INTO item_state (user_id, pack, kind, item_id, skill, card, due, introduced_on)
               SELECT user_id, pack, kind, item_id, %s, %s, %s, min(introduced_on) FROM item_state
               WHERE user_id = %s AND pack = %s AND kind = 'word' AND item_id = ANY(%s)
               GROUP BY user_id, pack, kind, item_id HAVING bool_or(ever_correct)
               ON CONFLICT DO NOTHING""",
            (skill, _dump(Card(due=now)), now, self.user_id, self.pack_id, list(word_ids)),
        )

    def states(self) -> list[ItemState]:
        rows = self.conn.execute(
            """SELECT kind, item_id, skill, due, introduced_on, ever_correct FROM item_state
               WHERE user_id = %s AND pack = %s ORDER BY due, kind, item_id, skill""",
            (self.user_id, self.pack_id),
        )
        return [
            ItemState(
                ItemKey(r["kind"], r["item_id"], r["skill"]), r["due"], r["introduced_on"], r["ever_correct"]
            )
            for r in rows
        ]

    def due(self, now: datetime) -> list[ItemState]:
        """Everything due until the end of the learning day, most overdue first."""
        today = self.clock.learning_day(now)
        return [s for s in self.states() if self.clock.learning_day(s.due) <= today]

    def recent_outcomes(self, item: ItemKey, limit: int) -> list[Outcome]:
        rows = self.conn.execute(
            """SELECT outcome FROM answers
               WHERE (user_id, pack, kind, item_id, skill) = (%s, %s, %s, %s, %s)
               ORDER BY seq DESC LIMIT %s""",
            (self.user_id, self.pack_id, *item, limit),
        )
        return [r["outcome"] for r in rows]

    def last_used_exercises(self, item: ItemKey) -> list[str]:
        """Exercise ids already used for this item, longest ago first."""
        rows = self.conn.execute(
            """SELECT exercise_id FROM answers
               WHERE (user_id, pack, kind, item_id, skill) = (%s, %s, %s, %s, %s) AND exercise_id IS NOT NULL
               GROUP BY exercise_id ORDER BY max(seq)""",
            (self.user_id, self.pack_id, *item),
        )
        return [r["exercise_id"] for r in rows]


def _dump(card: Card) -> Jsonb:
    return Jsonb(card.to_dict())


def _load(data: dict) -> Card:
    return Card.from_dict(data)
