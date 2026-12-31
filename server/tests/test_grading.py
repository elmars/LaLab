import pytest

from lalab.exercises import Exercise
from lalab.grading import grade_text


def grammar_exercise(**extra):
    return Exercise(
        id="g08-01", type="order", kind="grammar", item_id="g08", skill="use",
        prompt="Ich kaufe das Haus nicht.", accept=("Jag köper inte huset",),
        errors={"Jag köper huset inte": "inte_position"},
        tag_messages={"inte_position": "inte steht vor dem Objekt."},
        distinct_letters="åäö", **extra,
    )  # fmt: skip


def word_exercise(accept):
    return Exercise(
        id=f"word:{accept}:write", type="write_word", kind="word", item_id=accept, skill="write",
        prompt="", accept=(accept,), distinct_letters="åäö",
    )  # fmt: skip


@pytest.mark.parametrize(
    ("answer", "result"),
    [
        ("Jag köper inte huset", "correct"),
        ("jag ko\u0308per  inte huset. ", "correct"),  # decomposed ö, as some keyboards send it
        ("Jag koper inte huset", "wrong"),  # o is not ö
        ("Jag köper huset inte", "known_error"),
        ("", "wrong"),
        ("x" * 5000, "wrong"),
    ],
)
def test_grade_sentence(answer, result):
    assert grade_text(answer, grammar_exercise()).result == result


def test_known_error_explains_itself():
    grade = grade_text("Jag köper huset inte!", grammar_exercise())
    assert (grade.tag, grade.message) == ("inte_position", "inte steht vor dem Objekt.")


def test_hint_points_at_the_first_wrong_word():
    assert grade_text("Jag köper inte hus", grammar_exercise()).hint_index == 3
    assert grade_text("Jag köper", grammar_exercise()).hint_index == 2


@pytest.mark.parametrize(
    ("answer", "accept", "result"),
    [
        ("grannne", "granne", "typo"),
        ("garnne", "granne", "typo"),  # swapped letters
        ("hud", "hus", "wrong"),  # too short to tell a typo from another word
        ("manga", "många", "wrong"),
        ("mänga", "många", "wrong"),
        ("trevligg", "trevlig", "typo"),
        ("grunne", "granne", "typo"),  # one letter replaced
        ("gribne", "granne", "wrong"),  # two letters replaced
        ("rgannn", "granne", "wrong"),  # letters swapped and one replaced
    ],
)
def test_typos_in_single_words(answer, accept, result):
    assert grade_text(answer, word_exercise(accept)).result == result


def test_no_typos_in_grammar_because_one_letter_can_be_an_ending():
    assert grade_text("Jag köper inte huser", grammar_exercise()).result == "wrong"


def test_typographic_apostrophes_and_hyphens():
    assert grade_text("e\u2011post", word_exercise("e-post")).result == "correct"
