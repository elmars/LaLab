"""The plain arithmetic of learning together."""

from datetime import UTC, date, datetime

import pytest

from lalab.clock import Clock
from lalab.together import rules

ANNA, BEN = 1, 2
MONDAY = date(2027, 1, 11)


@pytest.mark.parametrize("day", range(11, 18))
def test_a_week_runs_from_monday_to_sunday(day):
    assert rules.week_of(date(2027, 1, day)) == MONDAY


def test_the_week_before_and_after():
    assert rules.week_of(date(2027, 1, 10)) == date(2027, 1, 4)
    assert rules.week_of(date(2027, 1, 18)) == date(2027, 1, 18)


def test_the_week_changes_at_four_in_the_morning():
    clock = Clock("Europe/Berlin", 4)
    before, after = datetime(2027, 1, 11, 2, 59, tzinfo=UTC), datetime(2027, 1, 11, 3, 0, tzinfo=UTC)
    assert rules.week_of(clock.learning_day(before)) == date(2027, 1, 4)
    assert rules.week_of(clock.learning_day(after)) == MONDAY


@pytest.mark.parametrize(
    ("kind", "anna", "ben", "winner"),
    [
        ("words", 5, 4, ANNA),
        ("words", 4, 5, BEN),
        ("words", 5, 5, None),
        ("words", 0, 0, None),
        ("voice", 90, 87, ANNA),
        ("voice", 87, 90, BEN),
        ("voice", 90, 88, None),
        ("voice", 88, 90, None),
        ("voice", 90, 90, None),
        ("voice", 3, 0, ANNA),
        ("voice", 2, 0, None),
    ],
)
def test_who_wins(kind, anna, ben, winner):
    assert rules.winner(kind, {ANNA: anna, BEN: ben}) == winner


def share(days, words):
    return rules.goal_share(rules.DAYS.both(*days), rules.WORDS.both(*words))


def test_what_one_person_can_contribute_is_limited():
    assert rules.DAYS.both(7, 2) == {"mine": 5, "theirs": 2, "total": 7, "goal": 8, "most": 5}
    assert rules.WORDS.both(3, 21) == {"mine": 3, "theirs": 20, "total": 23, "goal": 30, "most": 20}


def test_the_total_does_not_go_beyond_the_goal():
    assert rules.DAYS.both(5, 5)["total"] == 8
    assert rules.WORDS.both(20, 20)["total"] == 30


def test_nobody_fills_the_bar_alone():
    assert share((7, 0), (500, 0)) < 1
    assert share((5, 3), (20, 10)) == 1
    assert share((5, 2), (20, 10)) < 1
    assert share((5, 3), (20, 9)) < 1


def test_each_part_is_half_of_the_bar():
    assert share((0, 0), (0, 0)) == 0
    assert share((4, 4), (0, 0)) == 0.5
    assert share((0, 0), (15, 15)) == 0.5
    assert share((2, 2), (0, 0)) == 0.25


@pytest.mark.parametrize(
    ("raw", "clean"),
    [
        ("  Wer   am Sonntag\nkocht ", "Wer am Sonntag kocht"),
        ("a\x00b\x1b[31m", "ab[31m"),
        ("gut\u202egnal", "gutgnal"),
        ("\u200b \u2028", ""),
        ("\u200d", ""),
        ("\ud800x", "x"),
        ("Kochen 👨\u200d🍳", "Kochen 👨\u200d🍳"),
    ],
)
def test_free_text_becomes_one_visible_line(raw, clean):
    assert rules.one_line(raw) == clean
