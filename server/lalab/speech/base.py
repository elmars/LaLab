"""What a scoring service returns, and what the learner is told about it."""

from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from typing import Literal, Protocol

from ..pack import Sound, Sounds
from ..text import normalise

Verdict = Literal["pass", "deviates", "unsure", "no_speech", "not_recognised", "unavailable"]
Mark = Literal["good", "weak", "unclear"]
# The service itself draws the line for a mispronounced word at 60.
WEAK_BELOW = 60
UNCLEAR_UP_TO = 65


class SpeechUnavailable(Exception):
    """The service cannot answer right now. Never the learner's fault."""


@dataclass(frozen=True, slots=True)
class WordScore:
    text: str
    accuracy: float
    error_type: str
    # In spoken order. Most languages come without the names of the sounds.
    phone_scores: tuple[float | None, ...]


@dataclass(frozen=True, slots=True)
class Assessment:
    words: tuple[WordScore, ...]


class SpeechAssessor(Protocol):
    def assess(self, wav: bytes, reference: str, locale: str) -> Assessment: ...


@dataclass(frozen=True, slots=True)
class Expected:
    """One word that should be said, with every way to split it into sounds."""

    text: str
    ways: tuple[tuple[Sound, ...], ...] = ()
    minor: bool = False  # an article does not decide whether the word was the right one


@dataclass(frozen=True, slots=True)
class MarkedSound:
    letters: str
    mark: Mark


@dataclass(frozen=True, slots=True)
class MarkedWord:
    text: str
    sounds: tuple[MarkedSound, ...]


@dataclass(frozen=True, slots=True)
class Weakness:
    """The one thing worth working on."""

    word: str
    letters: str
    feature: str | None
    missing: bool = False


@dataclass(frozen=True, slots=True)
class Feedback:
    verdict: Verdict
    score: float | None = None
    words: tuple[MarkedWord, ...] = ()
    weakness: Weakness | None = None


def expected_words(
    text: str, article: str | None = None, ways: Sequence[Sounds] = ()
) -> tuple[Expected, ...]:
    """Splits a text into words. `ways` describes all of them but the article."""
    parts = [p for p in text.split() if normalise(p)]
    first = 1 if article else 0
    fitting = [way for way in ways if len(way) == len(parts) - first]
    return tuple(
        Expected(
            part.strip(".,!?…"),
            tuple(dict.fromkeys(way[i - first] for way in fitting)) if i >= first else (),
            minor=i < first,
        )
        for i, part in enumerate(parts)
    )


def judge(
    assessment: Assessment, expected: Sequence[Expected], switched_off: AbstractSet[str] = frozenset()
) -> Feedback:
    """Blames nobody unless the evidence is clear, and names one thing to work on at most."""
    heard = [w for w in assessment.words if w.error_type not in ("Insertion", "Omission")]
    if not heard:
        said_something_else = any(w.error_type == "Insertion" for w in assessment.words)
        return Feedback("not_recognised" if said_something_else else "no_speech")
    scores = _align(assessment, expected)
    major = [s for s, e in zip(scores, expected, strict=True) if not e.minor]
    if 2 * sum(not _recognised(s) for s in major) > len(major) or not any(map(_recognised, major)):
        return Feedback("not_recognised")
    words, weak = [], []
    for score, word in zip(scores, expected, strict=True):
        marked, weaknesses = _mark(score, word, switched_off)
        words.append(marked)
        weak += weaknesses
    accuracy = sum(s.accuracy if s else 0 for s in major) / len(major)
    if weak:
        _, weakness = min(weak, key=lambda w: w[0])
        return Feedback("deviates", accuracy, tuple(words), weakness)
    verdict = "pass" if accuracy > UNCLEAR_UP_TO else "unsure"
    return Feedback(verdict, accuracy, tuple(words))


def _align(assessment: Assessment, expected: Sequence[Expected]) -> list[WordScore | None]:
    """Finds the score of each expected word. None means that it was left out."""
    words = [w for w in assessment.words if w.error_type != "Insertion"]
    if len(words) == len(expected):
        return [None if w.error_type == "Omission" else w for w in words]
    result: list[WordScore | None] = []
    for word in expected:
        names = [normalise(w.text) for w in words]
        name = normalise(word.text)
        at = names.index(name) if name in names else None
        found = None if at is None else words[at]
        result.append(None if found is None or found.error_type == "Omission" else found)
        words = words if at is None else words[at + 1 :]
    return result


def _recognised(score: WordScore | None) -> bool:
    if score is None:
        return False
    if score.accuracy >= WEAK_BELOW:
        return True
    # One bad sound pulls a short word down. If the rest is bad as well, it was another word.
    known = sorted(s for s in score.phone_scores if s is not None)
    rest = known[1:]
    return bool(rest) and sum(rest) / len(rest) >= WEAK_BELOW


def _mark(
    score: WordScore | None, word: Expected, switched_off: AbstractSet[str]
) -> tuple[MarkedWord, list[tuple[float, Weakness]]]:
    if score is None:
        weakness = Weakness(word.text, word.text, None, missing=True)
        return MarkedWord(word.text, (MarkedSound(word.text, "weak"),)), [(0, weakness)]
    way = next((w for w in word.ways if len(w) == len(score.phone_scores)), None)
    if way is None:
        # The sounds cannot be told apart, so only the whole word is judged.
        mark = _grade(score.accuracy)
        weaknesses = [(score.accuracy, Weakness(word.text, word.text, None))] if mark == "weak" else []
        return MarkedWord(word.text, (MarkedSound(word.text, mark),)), weaknesses
    sounds, weaknesses = [], []
    for sound, value in zip(way, score.phone_scores, strict=True):
        mark = "unclear" if value is None or sound.feature in switched_off else _grade(value)
        sounds.append(MarkedSound(sound.letters, mark))
        if mark == "weak" and value is not None:
            weaknesses.append((value, Weakness(word.text, sound.letters, sound.feature)))
    return MarkedWord(word.text, tuple(sounds)), weaknesses


def _grade(score: float) -> Mark:
    return "weak" if score < WEAK_BELOW else "unclear" if score <= UNCLEAR_UP_TO else "good"
