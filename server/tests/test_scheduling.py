import uuid
from datetime import UTC, date, datetime, timedelta

import pytest
from conftest import NOW

from lalab.clock import Clock
from lalab.db import Database
from lalab.scheduling import ItemKey, Memory

HEAR, READ, WRITE = (ItemKey("word", "hus", skill) for skill in ("hear", "read", "write"))
GRAMMAR = ItemKey("grammar", "g01", "use")


@pytest.fixture
def conn(database_url):
    with Database(database_url) as db:
        db.migrate()
        with db.transaction() as connection:
            yield connection


@pytest.fixture
def memory(conn):
    user = conn.execute("INSERT INTO users (username) VALUES ('a') RETURNING id").fetchone()["id"]
    return Memory(conn, user, "sv", Clock("Europe/Berlin", 4))


def answer(memory, item, outcome="correct", now=NOW, answer_id=None):
    return memory.record_answer(item, outcome, answer_id or uuid.uuid4(), now)


def states(memory):
    return {(s.item.id, s.item.skill): s for s in memory.states()}


def test_same_answer_sent_twice_counts_once(memory):
    memory.introduce(READ, NOW)
    first_id = uuid.uuid4()
    assert answer(memory, READ, answer_id=first_id).counted
    before = states(memory)["hus", "read"]
    assert not answer(memory, READ, answer_id=first_id).counted
    assert states(memory)["hus", "read"] == before
    assert len(memory.recent_outcomes(READ, 10)) == 1


def test_better_answers_come_back_later(memory):
    due = {}
    for n, outcome in enumerate(("correct", "corrected", "wrong")):
        item = ItemKey("word", f"w{n}", "read")
        memory.introduce(item, NOW)
        due[outcome] = answer(memory, item, outcome).due
    assert due["wrong"] <= due["corrected"] <= due["correct"]
    assert due["wrong"] < due["correct"]
    assert due["wrong"] - NOW >= timedelta(hours=12)  # repeats within a session are not scheduled


def test_writing_unlocks_after_hearing_and_reading(memory):
    memory.introduce(HEAR, NOW)
    memory.introduce(READ, NOW)
    answer(memory, HEAR)
    assert ("hus", "write") not in states(memory)
    answer(memory, READ, "wrong")
    assert ("hus", "write") not in states(memory)
    answer(memory, READ)
    assert states(memory)["hus", "write"].due <= NOW
    assert WRITE in {s.item for s in memory.due(NOW)}


def test_word_without_audio_unlocks_after_reading(memory):
    memory.introduce(READ, NOW)
    answer(memory, READ)
    assert ("hus", "write") in states(memory)


def test_grammar_is_scheduled_once_a_day_but_every_answer_is_logged(memory):
    memory.introduce(GRAMMAR, NOW)
    answer(memory, GRAMMAR)
    due = states(memory)["g01", "use"].due
    answer(memory, GRAMMAR, "wrong", NOW + timedelta(minutes=1))
    assert states(memory)["g01", "use"].due == due
    assert memory.recent_outcomes(GRAMMAR, 10) == ["wrong", "correct"]


def test_answer_for_an_item_never_introduced(memory):
    with pytest.raises(LookupError):
        answer(memory, READ)


@pytest.mark.parametrize(
    ("moment", "day"),
    [
        (datetime(2027, 1, 11, 0, 30, tzinfo=UTC), date(2027, 1, 10)),  # 01:30 in Berlin
        (datetime(2027, 1, 11, 2, 59, tzinfo=UTC), date(2027, 1, 10)),  # 03:59
        (datetime(2027, 1, 11, 3, 0, tzinfo=UTC), date(2027, 1, 11)),  # 04:00
        (datetime(2027, 7, 11, 2, 0, tzinfo=UTC), date(2027, 7, 11)),  # 04:00 in summer
        (datetime(2027, 3, 28, 1, 59, tzinfo=UTC), date(2027, 3, 27)),  # 03:59, clocks just changed
        (datetime(2027, 3, 28, 2, 0, tzinfo=UTC), date(2027, 3, 28)),
    ],
)
def test_learning_day_starts_at_four(moment, day):
    assert Clock("Europe/Berlin", 4).learning_day(moment) == day


def test_people_and_languages_do_not_mix(memory, conn):
    memory.introduce(READ, NOW)
    other = conn.execute("INSERT INTO users (username) VALUES ('b') RETURNING id").fetchone()["id"]
    clock = Clock("Europe/Berlin", 4)
    assert Memory(conn, other, "sv", clock).states() == []
    assert Memory(conn, memory.user_id, "fi", clock).states() == []


def test_producing_a_word_also_shows_that_it_is_understood(memory):
    for item in (HEAR, READ):
        memory.introduce(item, NOW)
        answer(memory, item)
    later = NOW + timedelta(days=30)
    answer(memory, WRITE, now=later)
    after = states(memory)
    assert after["hus", "read"].due > later + timedelta(days=5), "no need to ask for the meaning as well"
    assert after["hus", "hear"].due < later, "listening is another matter"
    assert len(memory.recent_outcomes(READ, 10)) == 1, "what was not asked is no answer"


@pytest.mark.parametrize("outcome", ["corrected", "wrong"])
def test_only_what_was_right_at_once_covers_the_easier_skill(memory, outcome):
    for item in (HEAR, READ):
        memory.introduce(item, NOW)
        answer(memory, item)
    due = states(memory)["hus", "read"].due
    answer(memory, WRITE, outcome, now=NOW + timedelta(days=30))
    assert states(memory)["hus", "read"].due == due


def test_what_is_not_due_yet_stays_where_it_is(memory):
    for item in (HEAR, READ):
        memory.introduce(item, NOW)
        answer(memory, item)
    due = states(memory)["hus", "read"].due
    answer(memory, WRITE, now=NOW + timedelta(hours=1))
    assert states(memory)["hus", "read"].due == due
