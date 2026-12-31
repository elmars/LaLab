"""What a scoring service returns, and what the learner is told about it."""

from dataclasses import dataclass
from typing import Literal, Protocol

Verdict = Literal["pass", "deviates", "unsure", "no_speech", "not_recognised", "unavailable"]
WORD_RECOGNISED = 60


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
class PhoneTarget:
    """The one sound that is being practised."""

    word: int
    phone: int
    phones: int  # how many sounds the word has according to the pack


@dataclass(frozen=True, slots=True)
class Thresholds:
    # The service itself draws the line for a mispronounced word at 60.
    deviates_below: float = 60
    unsure_up_to: float = 65
    enabled: bool = True


def judge(assessment: Assessment, target: PhoneTarget, thresholds: Thresholds) -> Verdict:
    """Blames nobody unless the evidence is clear."""
    expected = [w for w in assessment.words if w.error_type != "Insertion"]
    if target.word >= len(expected) or expected[target.word].error_type == "Omission":
        return "no_speech"
    word = expected[target.word]
    scores = word.phone_scores
    if len(scores) != target.phones:
        # The sounds cannot be told apart, so nobody knows which score belongs to the target.
        return "unsure"
    others = [s for i, s in enumerate(scores) if i != target.phone and s is not None]
    if word.accuracy < WORD_RECOGNISED and others and sum(others) / len(others) < WORD_RECOGNISED:
        return "not_recognised"
    score = scores[target.phone]
    if score is None or not thresholds.enabled:
        return "unsure"
    if score < thresholds.deviates_below:
        return "deviates"
    return "unsure" if score <= thresholds.unsure_up_to else "pass"
