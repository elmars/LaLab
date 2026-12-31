"""Grades typed answers."""

from dataclasses import dataclass
from typing import Literal

from .exercises import Exercise
from .text import normalise

Result = Literal["correct", "typo", "known_error", "wrong"]
MAX_ANSWER_LENGTH = 500
MIN_TYPO_LENGTH = 5


@dataclass(frozen=True, slots=True)
class Grade:
    result: Result
    tag: str | None = None
    message: str | None = None
    # Position of the first word that differs from the closest accepted answer.
    hint_index: int | None = None


def grade_text(answer: str, exercise: Exercise) -> Grade:
    given = normalise(answer[: MAX_ANSWER_LENGTH + 1])
    accepted = [normalise(text) for text in exercise.accept]
    if given in accepted:
        return Grade("correct")
    hint = max(_first_difference(given, text) for text in accepted)
    for wrong_answer, tag in exercise.errors.items():
        if given == normalise(wrong_answer):
            return Grade("known_error", tag, exercise.tag_messages.get(tag), hint)
    # One letter can be a grammatical ending, so grammar never gets the benefit of the doubt.
    if exercise.kind == "word" and any(_is_typo(given, a, exercise.distinct_letters) for a in accepted):
        return Grade("typo")
    return Grade("wrong", hint_index=hint)


def _first_difference(given: str, accepted: str) -> int:
    left, right = given.split(), accepted.split()
    for index, (a, b) in enumerate(zip(left, right, strict=False)):
        if a != b:
            return index
    return min(len(left), len(right))


def _is_typo(given: str, accepted: str, distinct_letters: str) -> bool:
    left, right = given.split(), accepted.split()
    if len(left) != len(right):
        return False
    different = [(a, b) for a, b in zip(left, right, strict=True) if a != b]
    # Two slips are no slip, and in a short word one letter is a lot.
    return len(different) == 1 and _is_slip(*different[0], distinct_letters)


def _is_slip(given: str, accepted: str, distinct_letters: str) -> bool:
    if len(accepted) < MIN_TYPO_LENGTH or abs(len(given) - len(accepted)) > 1:
        return False
    for letter in distinct_letters:
        if given.count(letter) != accepted.count(letter):
            return False
    start = next((i for i, (a, b) in enumerate(zip(given, accepted, strict=False)) if a != b), None)
    if start is None:
        return True  # one letter more or less at the end
    a, b = given[start:], accepted[start:]
    if len(a) != len(b):
        return a[1:] == b or a == b[1:]
    return a[1:] == b[1:] or (a[:2] == b[1::-1] and a[2:] == b[2:])
