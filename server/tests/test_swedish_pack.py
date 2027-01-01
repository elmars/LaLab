"""The real content: free of mistakes the checker knows, and learnable from the first to the last day."""

import random
import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from conftest import NOW

from lalab.clock import Clock
from lalab.db import Database
from lalab.grading import grade_text
from lalab.pack import load_pack, validate_pack
from lalab.scheduling import Memory
from lalab.session import SILENT, Speech, compose_session, grammar_exercise, pattern_status, word_exercise

PACK = load_pack(Path(__file__).parents[2] / "packs" / "sv")


def test_content_has_no_known_mistakes():
    assert validate_pack(PACK) == []


def test_size_of_the_first_version():
    lessons = [w.lesson for w in PACK.words.values()]
    assert [lessons.count(n) for n in (1, 2, 3, 4)] == [26, 25, 25, 25]
    assert len(PACK.sentences) == 200
    assert [p.lesson for p in PACK.grammar.values()] == [1, 1, 2, 2, 3, 3, 4, 4]


ALOUD = Speech(lambda word, _: word.id, can_speak=True)


@pytest.mark.parametrize(
    ("right", "days", "speech"),
    [(1.0, 40, SILENT), (0.85, 45, SILENT), (0.7, 90, SILENT), (1.0, 40, ALOUD), (0.85, 50, ALOUD)],
)
def test_everything_is_reached_in_reasonable_time(database_url, right, days, speech):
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
    assert met == PACK.words.keys()
    assert "open" not in status.values()


def test_somebody_in_a_hurry_can_take_it_all_in_one_weekend(database_url):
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
    assert met == PACK.words.keys()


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
        ("bo", "write", "bo", "wrong"),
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
