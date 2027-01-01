import random
import uuid
from collections import Counter
from datetime import timedelta

import pytest
from conftest import NOW

from lalab.clock import Clock
from lalab.db import Database
from lalab.pack import Audio, Fallback, GrammarExercise, GrammarPattern, LanguagePack, PackMeta, Word
from lalab.scheduling import ItemKey, Memory
from lalab.session import (
    compose_session,
    grammar_exercise,
    grammar_unlocked,
    mix,
    pattern_status,
    word_exercise,
)

META = PackMeta(id="xx", name="Test", locale="xx-XX", base_language="de", distinct_letters="å")


def make_word(n, lesson=1, **extra):
    return Word(id=f"w{n}", lesson=lesson, text=f"ord{n}", pos="other", meanings=(f"wort{n}",), **extra)


def make_pattern(n, lesson=1, words=("ord0",), fallback=None):
    exercises = tuple(
        GrammarExercise(
            id=f"g{n}-{i:02}", type="translate", prompt="?", accept=(f"{words[i % len(words)]}",),
            holdout=i >= 12,
        )
        for i in range(14)
    )  # fmt: skip
    return GrammarPattern(
        id=f"g{n}", lesson=lesson, title="t", rule="r",
        examples=({"text": "a", "translation": "b"},), fallback=fallback, exercises=exercises,
    )  # fmt: skip


@pytest.fixture
def memory(database_url):
    with Database(database_url) as db:
        db.migrate()
        with db.transaction() as conn:
            user = conn.execute("INSERT INTO users (username) VALUES ('a') RETURNING id").fetchone()["id"]
            yield Memory(conn, user, "xx", Clock("Europe/Berlin", 4))


def compose(memory, pack, now=NOW, minutes=20, **extra):
    return compose_session(memory, pack, now, minutes, rng=random.Random(1), **extra)


def learn(memory, item, now=NOW, outcomes=("correct",), exercise="x"):
    memory.introduce(item, now)
    for n, outcome in enumerate(outcomes):
        memory.record_answer(item, outcome, uuid.uuid4(), now, f"{exercise}{n}")


def play(memory, steps, now, outcome="correct"):
    for step in steps:
        if step.exercise:
            if step.new:
                memory.introduce(step.exercise.item, now)
            memory.record_answer(step.exercise.item, outcome, uuid.uuid4(), now, step.exercise.id)


def of_kind(steps, kind):
    return [s for s in steps if s.exercise and s.exercise.kind == kind]


def test_first_session_introduces_five_words(memory):
    steps = compose(memory, LanguagePack(META, [make_word(n) for n in range(20)]))
    assert [s.type for s in steps[:5]] == ["intro"] * 5
    assert {s.exercise.item_id for s in steps[5:]} == {"w0", "w1", "w2", "w3", "w4"}
    assert all(s.new for s in steps)


def test_never_more_than_five_new_words_a_day(memory):
    pack = LanguagePack(META, [make_word(n) for n in range(20)])
    play(memory, compose(memory, pack)[:-2], NOW)  # leaves two words unanswered
    later = compose(memory, pack, NOW + timedelta(hours=3))
    assert sum(s.type == "intro" for s in later) == 2
    play(memory, later, NOW + timedelta(hours=3))
    assert not [s for s in compose(memory, pack, NOW + timedelta(hours=6)) if s.type == "intro"]
    assert sum(s.type == "intro" for s in compose(memory, pack, NOW + timedelta(days=1))) == 5


def test_a_new_skill_of_an_old_word_is_not_a_new_word(memory):
    pack = LanguagePack(META, [make_word(n) for n in range(20)])
    learn(memory, ItemKey("word", "w0", "read"), outcomes=("wrong",))
    tomorrow = NOW + timedelta(days=1)
    learn(memory, ItemKey("word", "w0", "read"), tomorrow)  # right today, so writing starts today
    assert sum(s.type == "intro" for s in compose(memory, pack, tomorrow)) == 5


def test_long_break_is_capped_and_brings_nothing_new(memory):
    pack = LanguagePack(META, [make_word(n) for n in range(320)])
    for n in range(300):
        learn(memory, ItemKey("word", f"w{n}", "read"))
    steps = compose(memory, pack, NOW + timedelta(days=28))
    assert len(steps) == 60
    assert not any(s.new for s in steps)


def test_short_session_only_reviews(memory):
    pack = LanguagePack(META, [make_word(n) for n in range(100)])
    for n in range(20):
        learn(memory, ItemKey("word", f"w{n}", "read"))
    steps = compose(memory, pack, NOW + timedelta(days=28), minutes=7)
    assert steps
    assert not any(s.new for s in steps)


def test_session_never_exceeds_its_time(memory):
    pack = LanguagePack(META, [make_word(n) for n in range(200)])
    for n in range(100):
        learn(memory, ItemKey("word", f"w{n}", "read"))
    for minutes in (3, 7, 20):
        steps = compose(memory, pack, NOW + timedelta(days=28), minutes=minutes)
        assert 0 < sum(s.seconds for s in steps) <= minutes * 60


def words_known(memory, count=1, now=NOW):
    for n in range(count):
        learn(memory, ItemKey("word", f"w{n}", "read"), now)


def test_new_pattern_starts_with_the_rule_and_four_exercises_in_a_row(memory):
    pack = LanguagePack(META, [make_word(n) for n in range(9)], grammar=[make_pattern(1)])
    words_known(memory, 3)
    steps = compose(memory, pack, NOW + timedelta(days=1))
    rule = next(i for i, s in enumerate(steps) if s.type == "rule")
    block = steps[rule + 1 : rule + 5]
    assert [s.exercise.item_id for s in block] == ["g1"] * 4
    assert len({s.exercise.id for s in block}) == 4
    assert len(of_kind(steps, "grammar")) == 4
    assert not [s for s in steps if s.type == "intro"]  # a new rule or new words, not both


def test_pattern_waits_until_its_words_are_known(memory):
    pack = LanguagePack(META, [make_word(n) for n in range(9)], grammar=[make_pattern(1, words=("ord8",))])
    words_known(memory, 3)
    assert grammar_unlocked(memory, pack, NOW + timedelta(days=1)) is None


@pytest.mark.parametrize(
    ("right", "wrong", "days", "unlocked"),
    [(8, 2, 2, "g2"), (7, 3, 2, None), (10, 0, 1, None), (9, 0, 5, None)],
)
def test_next_pattern_needs_eight_of_ten_and_two_days(memory, right, wrong, days, unlocked):
    pack = LanguagePack(META, [make_word(0)], grammar=[make_pattern(1), make_pattern(2)])
    words_known(memory)
    learn(memory, ItemKey("grammar", "g1", "use"), NOW, ["wrong"] * wrong + ["correct"] * right)
    assert grammar_unlocked(memory, pack, NOW + timedelta(days=days)) == unlocked


def test_correct_after_a_hint_does_not_count_as_mastered(memory):
    pack = LanguagePack(META, [make_word(0)], grammar=[make_pattern(1), make_pattern(2)])
    words_known(memory)
    learn(memory, ItemKey("grammar", "g1", "use"), NOW, ["corrected"] * 10)
    assert grammar_unlocked(memory, pack, NOW + timedelta(days=3)) is None


FALLBACK = {"below": 0.6, "after_lesson": 7}


def test_stubborn_pattern_is_parked_and_returns_after_a_later_lesson(memory):
    words = [make_word(0), make_word(1, lesson=2), make_word(8, lesson=8)]
    pack = LanguagePack(META, words, grammar=[make_pattern(1, fallback=FALLBACK), make_pattern(2)])
    words_known(memory)
    learn(memory, ItemKey("grammar", "g1", "use"), NOW, ["wrong"] * 5 + ["correct"] * 5)
    later = NOW + timedelta(days=2)
    assert grammar_unlocked(memory, pack, later) == "g2"
    assert "g1" not in {s.exercise.item_id for s in of_kind(compose(memory, pack, later), "grammar")}
    learn(memory, ItemKey("word", "w8", "read"), later)
    assert "g1" in {s.exercise.item_id for s in of_kind(compose(memory, pack, later), "grammar")}


def test_practised_patterns_are_mixed(memory):
    pack = LanguagePack(META, [make_word(n) for n in range(30)], grammar=[make_pattern(1), make_pattern(2)])
    words_known(memory, 30)
    learn(memory, ItemKey("grammar", "g1", "use"), NOW, ["correct"] * 10)
    learn(memory, ItemKey("grammar", "g2", "use"), NOW, ["correct"] * 4)
    steps = compose(memory, pack, NOW + timedelta(days=28))
    patterns = [s.exercise.item_id if s.exercise.kind == "grammar" else None for s in steps]
    assert Counter(patterns)["g2"] == 3
    assert not any(a and a == b for a, b in zip(patterns, patterns[1:], strict=False))


def test_same_exercise_does_not_come_back_before_the_others(memory):
    pack = LanguagePack(META, [make_word(0)], grammar=[make_pattern(1)])
    words_known(memory)
    seen, now = [], NOW + timedelta(days=1)
    for _ in range(4):
        steps = compose(memory, pack, now)
        seen += [s.exercise.id for s in of_kind(steps, "grammar")]
        play(memory, steps, now, "wrong")
        now += timedelta(days=1)
    assert len(seen) == 13
    assert len(set(seen[:12])) == 12


def test_holdouts_and_reported_exercises_never_appear(memory):
    pack = LanguagePack(META, [make_word(0)], grammar=[make_pattern(1)])
    words_known(memory)
    seen, now = set(), NOW + timedelta(days=1)
    for _ in range(10):
        steps = compose(memory, pack, now, hidden={"g1-00"})
        seen |= {s.exercise.id for s in of_kind(steps, "grammar")}
        play(memory, steps, now, "wrong")
        now += timedelta(days=1)
    assert seen == {f"g1-{n:02}" for n in range(1, 12)}


def test_mix_avoids_neighbours_whenever_possible():
    rng = random.Random(3)
    for _ in range(300):
        counts = [rng.randint(0, 6) for _ in range(4)]
        patterns = [[f"g{i}"] * n for i, n in enumerate(counts[1:])]
        result = mix(["w"] * counts[0], patterns, rng)
        assert Counter(result) == Counter(["w"] * counts[0] + [g for p in patterns for g in p])
        clashes = sum(a == b != "w" for a, b in zip(result, result[1:], strict=False))
        biggest, total = max(counts[1:]), sum(counts)
        assert clashes == max(0, 2 * biggest - total - 1)


def test_writing_a_noun_asks_for_the_article():
    words = [
        Word(id="hus", lesson=1, text="hus", pos="noun", article="ett", meanings=("Haus",)),
        Word(id="bil", lesson=1, text="bil", pos="noun", article="en", meanings=("Auto",)),
    ]
    exercise = word_exercise(LanguagePack(META, words), words[0], "write", random.Random(1))
    assert exercise.accept == ("ett hus",)
    assert exercise.errors == {"hus": "article_missing", "en hus": "article_wrong"}


def test_writing_accepts_every_word_with_the_same_meaning():
    words = [make_word(1), make_word(2)]
    words[1] = words[1].model_copy(update={"meanings": ("wort1",)})
    exercise = word_exercise(LanguagePack(META, words), words[0], "write", random.Random(1))
    assert set(exercise.accept) == {"ord1", "ord2"}


def test_listening_offers_four_different_meanings():
    audio = {"file": "a.mp3", "source": "s", "licence": "l"}
    words = [make_word(n, audio=audio) for n in range(6)]
    exercise = word_exercise(LanguagePack(META, words), words[0], "hear", random.Random(1))
    assert len(set(exercise.choices)) == 4
    assert exercise.accept[0] in exercise.choices


def order_exercise(answer, choices=(), names=()):
    source = GrammarExercise(id="g1-01", type="order", prompt="?", accept=(answer,), choices=choices)
    pattern = make_pattern(1).model_copy(update={"exercises": (source,)})
    pack = LanguagePack(META.model_copy(update={"names": names}), [make_word(0)], grammar=[pattern])
    return grammar_exercise(pack, pattern, source)


def test_ordering_shows_the_words_shuffled():
    exercise = order_exercise("Ett två tre fyra fem")
    assert sorted(exercise.choices) == ["ett", "fem", "fyra", "tre", "två"]
    assert exercise.choices != ("ett", "två", "tre", "fyra", "fem")


def test_capital_letter_does_not_reveal_the_first_word():
    assert "Ord0" not in order_exercise("Ord0 kommer.").choices


def test_names_keep_their_capital_letter():
    assert "Anna" in order_exercise("Anna köper ett hus.", names=("Anna",)).choices


def test_punctuation_is_not_part_of_a_tile():
    assert set(order_exercise("Kommer du, Anna?", names=("Anna",)).choices) == {"kommer", "du", "Anna"}


def test_repeated_words_get_a_tile_each():
    assert sorted(order_exercise("han ser att han kommer").choices) == ["att", "han", "han", "kommer", "ser"]


def test_tiles_written_in_the_pack_are_kept():
    assert order_exercise("ett två", choices=("två", "ett", "tre")).choices == ("två", "ett", "tre")


def reading(word, **meta):
    pack = LanguagePack(META.model_copy(update=meta), [word])
    return set(word_exercise(pack, word, "read", random.Random(1)).accept)


def test_meanings_that_are_accepted_but_not_shown():
    word = make_word(1, accept_meanings=("wohnt",))
    assert reading(word) == {"wort1", "wohnt"}
    pack = LanguagePack(META, [word])
    assert word_exercise(pack, word, "write", random.Random(1)).prompt == "wort1"


def test_nouns_may_be_answered_with_an_article():
    noun = make_word(1).model_copy(update={"pos": "noun", "article": "en"})
    assert reading(noun, base_articles=("das", "ein")) == {"wort1", "das wort1", "ein wort1"}
    assert reading(make_word(2), base_articles=("das",)) == {"wort2"}


def test_right_choice_is_not_always_in_the_same_place():
    positions = set()
    for n in range(20):
        source = GrammarExercise(
            id=f"g1-{n}", type="choice", prompt="?", accept=("ja",), choices=("ja", "nej", "kanske")
        )
        pattern = make_pattern(1).model_copy(update={"exercises": (source,)})
        pack = LanguagePack(META, [make_word(0)], grammar=[pattern])
        exercise = grammar_exercise(pack, pattern, source)
        assert sorted(exercise.choices) == ["ja", "kanske", "nej"]
        positions.add(exercise.choices.index("ja"))
    assert positions == {0, 1, 2}


def master(memory, pattern_id, day):
    item = ItemKey("grammar", pattern_id, "use")
    memory.introduce(item, day)
    for n in range(10):
        memory.record_answer(item, "correct", uuid.uuid4(), day, f"x{n}")


def fail(memory, pattern_id, day):
    item = ItemKey("grammar", pattern_id, "use")
    memory.introduce(item, day)
    for n in range(10):
        memory.record_answer(item, "wrong", uuid.uuid4(), day, f"x{n}")


def test_a_mastered_pattern_comes_back_when_it_is_due_with_one_exercise(memory):
    pack = LanguagePack(META, [make_word(0)], grammar=[make_pattern(1)])
    learn(memory, ItemKey("word", "w0", "read"))
    master(memory, "g1", NOW)
    kinds = [s.exercise.kind for s in compose(memory, pack, NOW + timedelta(days=30)) if s.exercise]
    assert kinds.count("grammar") == 1
    assert "grammar" not in [s.exercise.kind for s in compose(memory, pack, NOW) if s.exercise]


def test_words_run_at_most_one_lesson_ahead_of_grammar(memory):
    words = [make_word(n, lesson=n) for n in (1, 2, 3)]
    patterns = [make_pattern(n, lesson=n, words=(f"ord{n}",)) for n in (1, 2)]
    pack = LanguagePack(META, words, grammar=patterns)
    first = [s.card_id for s in compose(memory, pack) if s.type == "intro"]
    assert first == ["w1", "w2"]
    learn(memory, ItemKey("word", "w1", "read"))
    learn(memory, ItemKey("word", "w2", "read"))
    master(memory, "g1", NOW)
    later = NOW + timedelta(days=1)  # too early for the next pattern, so it is a day for words
    assert [s.card_id for s in compose(memory, pack, later) if s.type == "intro"] == ["w3"]


def test_status_of_each_pattern(memory):
    parking = Fallback(below=0.6, after_lesson=2)
    patterns = [make_pattern(1), make_pattern(2, fallback=parking), make_pattern(3), make_pattern(4)]
    pack = LanguagePack(META, [make_word(0), make_word(3, lesson=3)], grammar=patterns)
    learn(memory, ItemKey("word", "w0", "read"))
    master(memory, "g1", NOW)
    fail(memory, "g2", NOW)
    fail(memory, "g3", NOW)
    expected = {"g1": "mastered", "g2": "parked", "g3": "practising", "g4": "open"}
    assert pattern_status(memory, pack, NOW) == expected
    learn(memory, ItemKey("word", "w3", "read"))
    assert pattern_status(memory, pack, NOW)["g2"] == "practising"


def test_words_without_a_recording_are_not_asked_by_ear(memory):
    sound = Audio(file="a.mp3", source="test", licence="CC0")
    pack = LanguagePack(META, [make_word(0), make_word(1, audio=sound)])
    asked = {(s.exercise.item_id, s.exercise.skill) for s in compose(memory, pack) if s.exercise}
    assert asked == {("w0", "read"), ("w1", "read"), ("w1", "hear")}


def test_wrong_choices_are_words_of_the_same_kind():
    nouns = [make_word(n).model_copy(update={"pos": "noun", "article": "en"}) for n in range(4)]
    pack = LanguagePack(META, [*nouns, *(make_word(n) for n in range(4, 20))])
    for seed in range(10):
        choices = word_exercise(pack, nouns[0], "hear", random.Random(seed)).choices
        assert set(choices) == {"wort0", "wort1", "wort2", "wort3"}


def test_two_tiles_are_never_shown_in_the_right_order():
    for answer in ("ett två", "två ett"):
        assert " ".join(order_exercise(answer).choices) != answer


def test_the_meaning_is_not_asked_on_a_day_when_the_word_has_to_be_produced(memory):
    audio = Audio(file="a.mp3", source="t", licence="CC0")
    pack = LanguagePack(META, [make_word(n, audio=audio) for n in range(3)])
    for n in range(3):
        for skill in ("hear", "read"):
            learn(memory, ItemKey("word", f"w{n}", skill))
    later = NOW + timedelta(days=30)
    asked = {(s.exercise.item_id, s.exercise.skill) for s in compose(memory, pack, later) if s.exercise}
    assert asked == {(f"w{n}", skill) for n in range(3) for skill in ("hear", "write")}
    memory.record_answer(ItemKey("word", "w0", "write"), "wrong", uuid.uuid4(), later)
    again = {(s.exercise.item_id, s.exercise.skill) for s in compose(memory, pack, later) if s.exercise}
    assert ("w0", "read") in again, "after a mistake it is worth asking"
