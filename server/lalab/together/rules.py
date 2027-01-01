"""The numbers and rules of learning together, all in one place."""

import unicodedata
from dataclasses import dataclass
from datetime import date, timedelta
from typing import Literal

Kind = Literal["words", "voice"]

MAX_CONNECTIONS = 10  # of one person

# Word duel
MAX_TASKS = 10
MIN_SHARED_WORDS = 5

# Pronunciation duel
VOICE_TRIES = 3
CLEAR_LEAD = 3  # points. The measurement is not finer than that.
RECENT_WORDS = 5  # not asked again so soon

# Both kinds
DUEL_LASTS = timedelta(days=7)
FINISHED_SHOWN = 5

# Weekly goal
ANSWERS_FOR_A_DAY = 10

# Weekly stake
MAX_STAKE = 80

INVISIBLE = ("Cc", "Cf", "Cs")
JOINER = "\u200d"  # holds some emoji together


@dataclass(frozen=True, slots=True)
class Part:
    """One half of the weekly goal. `most` is what one person can contribute, so that it takes both."""

    goal: int
    most: int

    def both(self, mine: int, theirs: int) -> dict[str, int]:
        mine, theirs = min(mine, self.most), min(theirs, self.most)
        total = min(mine + theirs, self.goal)
        return {"mine": mine, "theirs": theirs, "total": total, "goal": self.goal, "most": self.most}


DAYS = Part(goal=8, most=5)
WORDS = Part(goal=30, most=20)


def goal_share(*parts: dict[str, int]) -> float:
    """How full the bar is, from 0 to 1. Each part counts the same."""
    return sum(p["total"] / p["goal"] for p in parts) / len(parts)


def week_of(day: date) -> date:
    """The Monday that names the week of a learning day."""
    return day - timedelta(days=day.weekday())


def winner(kind: Kind, scores: dict[int, int]) -> int | None:
    """Who won, or None for a draw."""
    (best, high), (_, low) = sorted(scores.items(), key=lambda s: -s[1])
    return best if high - low >= (CLEAR_LEAD if kind == "voice" else 1) else None


def one_line(text: str) -> str:
    """Without line breaks and characters that nobody can see. Empty if nothing is left to read."""
    visible = "".join(
        c for c in text if c.isspace() or c == JOINER or unicodedata.category(c) not in INVISIBLE
    )
    line = " ".join(visible.split())
    return line if line.strip(JOINER + " ") else ""


def role(person: int, who: int | None) -> Literal["me", "partner"] | None:
    """How somebody is called in replies to `person`."""
    return None if who is None else "me" if who == person else "partner"
