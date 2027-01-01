"""The real content: free of mistakes the checker knows, and learnable from the first to the last day."""

import random
import uuid
from collections import Counter
from datetime import timedelta
from pathlib import Path

import pytest
from conftest import NOW

from lalab.clock import Clock
from lalab.db import Database
from lalab.grading import grade_text
from lalab.pack import load_pack, validate_pack
from lalab.personal import Value
from lalab.scheduling import Memory
from lalab.session import (
    SILENT,
    Speech,
    compose_session,
    grammar_exercise,
    level_of,
    pattern_status,
    word_exercise,
)
from lalab.text import tokens

PACK = load_pack(Path(__file__).parents[2] / "packs" / "sv")
LAST = 44  # lessons
A1 = 20  # of these belong to level A1


def test_content_has_no_known_mistakes():
    assert validate_pack(PACK) == []


def test_every_lesson_is_complete():
    words = Counter(w.lesson for w in PACK.words.values())
    sentences = Counter(s.lesson for s in PACK.sentences.values())
    assert list(words) == list(range(1, LAST + 1)), "no lesson is missing, and they come in order"
    for lesson in range(1, LAST + 1):
        assert 25 <= words[lesson] <= 30
        assert sentences[lesson] >= 45
        assert [p.lesson for p in PACK.grammar.values()].count(lesson) == 2


def test_lessons_lead_to_levels():
    assert level_of(PACK, 1) == {"name": "A1", "lesson": 1, "of": 20}
    assert level_of(PACK, 20) == {"name": "A1", "lesson": 20, "of": 20}
    assert level_of(PACK, 21) == {"name": "A2", "lesson": 1, "of": 24}
    assert level_of(PACK, 45) is None


def test_the_past_comes_only_once_it_has_been_explained():
    """A dictionary knows all forms of a verb from the start, the learner does not."""
    past = {"köpte", "bodde", "hette", "hade", "arbetade", "gick", "åt", "såg", "drack", "ringde", "gjorde"}
    for sentence in PACK.sentences.values():
        assert sentence.lesson >= 17 or not past.intersection(tokens(sentence.text)), sentence.id


def test_sentences_stay_right_for_anybody():
    """Somebody with long names, and somebody whose people have other pronouns than the defaults."""
    swapped = {"han": "hon", "hon": "hen"}
    other = PACK.personal({
        key: Value("Ann-Marie Östergren", swapped.get(q.default_pronoun or ""))
        for key, q in PACK.about.items()
    })  # fmt: skip
    assert validate_pack(other) == []


ALOUD = Speech(lambda word, _: word.id, can_speak=True)


@pytest.mark.parametrize(
    ("right", "days", "speech", "lesson"),
    [
        (1.0, 40, SILENT, 4),
        (0.85, 45, SILENT, 4),
        (0.7, 90, SILENT, 4),
        (1.0, 40, ALOUD, 4),
        (0.85, 50, ALOUD, 4),
        (1.0, 150, SILENT, A1),
    ],
)
def test_lessons_are_reached_in_reasonable_time(database_url, right, days, speech, lesson):
    rng = random.Random(3)
    met: set[str] = set()
    with Database(database_url) as db:
        db.migrate()
        with db.transaction() as conn:
            user = conn.execute("INSERT INTO users (username) VALUES ('a') RETURNING id").fetchone()["id"]
            memory = Memory(conn, user, "sv", Clock("Europe/Berlin", 4), speech_enabled=speech.can_speak)
            for day in range(days):
                now = NOW + timedelta(days=day)
                steps = compose_session(memory, PACK, now, 20, rng=rng, speech=speech)
                assert sum(s.seconds for s in steps) <= 20 * 60
                assert steps or len(met) == len(PACK.words), f"nothing to do on day {day}"
                for step in steps:
                    met |= {step.card_id} if step.type == "intro" else set()
                    if exercise := step.exercise:
                        if step.new:
                            memory.introduce(exercise.item, now)
                        outcome = "correct" if rng.random() < right else "wrong"
                        memory.record_answer(exercise.item, outcome, uuid.uuid4(), now, exercise.id)
            status = pattern_status(memory, PACK, NOW + timedelta(days=days))
    assert met >= {w.id for w in PACK.words.values() if w.lesson <= lesson}
    assert "open" not in {status[g.id] for g in PACK.grammar.values() if g.lesson <= lesson}


def test_somebody_in_a_hurry_can_take_four_lessons_in_one_weekend(database_url):
    with Database(database_url) as db:
        db.migrate()
        with db.transaction() as conn:
            user = conn.execute("INSERT INTO users (username) VALUES ('a') RETURNING id").fetchone()["id"]
            memory, met = Memory(conn, user, "sv", Clock("Europe/Berlin", 4)), set()
            for number in range(70):
                now = NOW + timedelta(days=number // 35, minutes=number % 35)
                steps = compose_session(memory, PACK, now, 20, rng=random.Random(number), extra=True)
                assert steps, f"session {number} is empty"
                for step in steps:
                    met |= {step.card_id} if step.type == "intro" else set()
                    if step.exercise and not step.practice:
                        if step.new:
                            memory.introduce(step.exercise.item, now)
                        memory.record_answer(
                            step.exercise.item, "correct", uuid.uuid4(), now, step.exercise.id
                        )
    assert met >= {w.id for w in PACK.words.values() if w.lesson <= 4}


def test_every_answer_in_the_pack_is_graded_as_intended():
    for pattern in PACK.grammar.values():
        for source in pattern.exercises:
            exercise = grammar_exercise(PACK, pattern, source)
            for answer in source.accept:
                assert grade_text(answer, exercise).result == "correct", (source.id, answer)
            for error in source.errors:
                grade = grade_text(error.answer, exercise)
                assert (grade.result, grade.message) == ("known_error", pattern.tags[error.tag]), source.id


@pytest.mark.parametrize(
    ("word", "skill", "answer", "result"),
    [
        ("hus", "read", "das Haus", "correct"),
        ("hus", "write", "ett hus", "correct"),
        ("hus", "write", "en hus", "known_error"),
        ("hus", "write", "hus", "known_error"),
        ("bo", "read", "wohnt", "correct"),
        ("bo", "write", "bo", "known_error"),
        ("heta", "read", "heissen", "correct"),
        ("i-dag", "write", "idag", "correct"),
        ("från", "read", "von", "correct"),
        ("köpa", "write", "koper", "wrong"),
        ("det", "read", "es", "correct"),
        ("bord", "write", "ett brod", "wrong"),  # four letters are too few to call it a typo
        ("hus", "write", "et hus", "wrong"),
        ("lampa", "write", "en lammpa", "typo"),
        ("lampa", "write", "en lampan", "known_error"),
        ("lampa", "write", "lampor", "known_error"),
        ("hantverkare", "write", "en hantverkre", "typo"),
    ],
)
def test_natural_answers_to_words(word, skill, answer, result):
    exercise = word_exercise(PACK, PACK.words[word], skill, random.Random(1))
    assert grade_text(answer, exercise).result == result
