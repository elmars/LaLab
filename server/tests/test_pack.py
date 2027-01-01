import pytest
from packs import base_pack, noun, write_pack

from lalab import pack as pack_module
from lalab.pack import load_pack, validate_pack


@pytest.fixture
def data():
    return base_pack()


def errors(tmp_path, data):
    return [(e.file, e.id, e.code) for e in validate_pack(load_pack(write_pack(tmp_path, data)))]


def test_valid_pack_has_no_errors(tmp_path, data):
    assert errors(tmp_path, data) == []


def test_words_used_are_derived_from_the_text(tmp_path, data):
    pack = load_pack(write_pack(tmp_path, data))
    assert pack.sentences["s1"].uses == {"jag", "köpa", "inte", "hus"}
    assert pack.grammar["g08"].exercises[0].uses == {"jag", "köpa", "inte", "hus"}


def test_noun_without_article(tmp_path, data):
    del data["words"][0]["article"]
    assert errors(tmp_path, data) == [("words.yaml", "hus", "noun_without_article")]


def test_word_with_too_few_sentences(tmp_path, data):
    data["words"].append(noun("sol", article="en", meaning="Sonne"))
    assert errors(tmp_path, data) == [("words.yaml", "sol", "too_few_sentences")]


def test_too_few_training_exercises(tmp_path, data):
    data["grammar"][0]["exercises"].pop(0)
    assert errors(tmp_path, data) == [("grammar/g08.yaml", "g08", "too_few_exercises")]


def test_missing_holdout_exercises(tmp_path, data):
    data["grammar"][0]["exercises"].pop()
    assert errors(tmp_path, data) == [("grammar/g08.yaml", "g08", "too_few_holdouts")]


def test_rule_too_long(tmp_path, data):
    data["grammar"][0]["rule"] = "Wort " * 61
    assert errors(tmp_path, data) == [("grammar/g08.yaml", "g08", "rule_too_long")]


def test_sentence_with_word_from_later_lesson(tmp_path, data):
    data["sentences"].append({**data["sentences"][0], "id": "s3", "lesson": 1})
    assert errors(tmp_path, data) == [("sentences.yaml", "s3", "word_not_taught_yet: inte")]


def test_unknown_word(tmp_path, data):
    data["sentences"].append({**data["sentences"][0], "id": "s3", "text": "Jag köper bilen."})
    assert errors(tmp_path, data) == [("sentences.yaml", "s3", "unknown_word: bilen")]


def test_ai_sentence_needs_a_second_check(tmp_path, data):
    data["sentences"][0]["source"] = "ai"
    assert errors(tmp_path, data) == [("sentences.yaml", "s1", "ai_text_not_checked")]
    data["sentences"][0]["checked_by"] = "second-model"
    assert errors(tmp_path, data) == []


def test_error_tag_without_explanation(tmp_path, data):
    data["grammar"][0]["exercises"][0]["errors"][0]["tag"] = "oops"
    assert errors(tmp_path, data) == [("grammar/g08.yaml", "g08-01", "unknown_tag: oops")]


def test_known_error_must_not_be_an_accepted_answer(tmp_path, data):
    data["grammar"][0]["exercises"][0]["errors"][0]["answer"] = "jag köper inte huset."
    assert errors(tmp_path, data) == [("grammar/g08.yaml", "g08-01", "error_equals_answer")]


def test_choice_must_contain_the_answer(tmp_path, data):
    data["grammar"][0]["exercises"][0] |= {"type": "choice", "choices": ["Jag inte köper huset", "Inte jag"]}
    assert errors(tmp_path, data) == [("grammar/g08.yaml", "g08-01", "answer_not_in_choices")]


def test_duplicate_ids(tmp_path, data):
    data["sentences"].append(data["sentences"][0])
    assert errors(tmp_path, data) == [("sentences.yaml", "s1", "duplicate_id")]


def test_command_line_fails_on_errors(tmp_path, data, capsys):
    assert pack_module.main([str(write_pack(tmp_path, data))]) == 0
    del data["words"][0]["article"]
    assert pack_module.main([str(write_pack(tmp_path, data))]) == 1
    assert "noun_without_article" in capsys.readouterr().err


def test_expressions_of_several_words_are_recognised(tmp_path, data):
    data["words"] += [
        {"id": "i", "lesson": 1, "text": "i", "pos": "other", "meanings": ["in"]},
        {"id": "i-dag", "lesson": 2, "text": "i dag", "pos": "other", "meanings": ["heute"],
         "accept": ["idag"]},
    ]  # fmt: skip
    sentence = {"id": "s9", "lesson": 2, "translation": "x", "source": "author"}
    data["sentences"] += [
        sentence | {"text": "Jag köper huset i dag."},
        sentence | {"id": "s10", "text": "Idag!"},
    ]
    pack = load_pack(write_pack(tmp_path, data))
    assert pack.sentences["s9"].uses == {"jag", "köpa", "hus", "i-dag"}
    assert pack.sentences["s10"].uses == {"i-dag"}


def test_part_of_an_expression_is_not_a_word_of_its_own(tmp_path, data):
    data["words"].append({"id": "i-dag", "lesson": 1, "text": "i dag", "pos": "other", "meanings": ["heute"]})
    data["sentences"].append(
        {"id": "s9", "lesson": 2, "text": "Jag köper dag.", "translation": "x", "source": "author"}
    )
    assert "unknown_word: dag" in {code for _, _, code in errors(tmp_path, data)}


def test_numbers_in_digits_need_no_word(tmp_path, data):
    data["sentences"].append(
        {"id": "s9", "lesson": 2, "text": "Jag köper 20 hus.", "translation": "x", "source": "author"}
    )
    assert errors(tmp_path, data) == []


def change_first_exercise(data, **changes):
    data["grammar"][0]["exercises"][0].update(changes)


def test_answers_must_be_possible_with_the_tiles(tmp_path, data):
    change_first_exercise(data, accept=["Jag köper inte huset", "Inte huset köper jag i"])
    assert ("grammar/g08.yaml", "g08-01", "not_possible_with_tiles") in errors(tmp_path, data)


def test_known_errors_must_be_possible_with_the_tiles(tmp_path, data):
    change_first_exercise(data, errors=[{"answer": "Jag köper hus inte", "tag": "inte_position"}])
    assert errors(tmp_path, data) == [("grammar/g08.yaml", "g08-01", "not_possible_with_tiles")]


@pytest.mark.parametrize(
    ("prompt", "sentence", "code"),
    [
        ("Jag ___ inte huset. (kaufen)", "Jag köper inte huset.", None),
        ("ett hus, jag ___ huset", "Jag köper huset.", None),
        ("Jag ___ huset.", "Jag köper inte huset.", "gap_does_not_fit"),
        ("Jag köper inte huset.", "Jag köper inte huset.", "gap_does_not_fit"),
        ("Jag ___ inte huset.", None, "gap_does_not_fit"),
    ],
)
def test_gap_and_whole_sentence_belong_together(tmp_path, data, prompt, sentence, code):
    change_first_exercise(data, type="gap", prompt=prompt, sentence=sentence, accept=["köper"], errors=[])
    assert errors(tmp_path, data) == ([("grammar/g08.yaml", "g08-01", code)] if code else [])


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"hus": "h u"}, "sounds_do_not_spell_the_word"),
        ({"hus": ["h u s", "h o s"]}, "sounds_do_not_spell_the_word"),
        ({"hus": "h u=nope s"}, "unknown_feature: nope"),
        ({"haus": "h"}, "unknown_word"),
        ({"hus": None}, "word_without_sounds"),
    ],
)
def test_mistakes_in_the_sounds(tmp_path, change, code):
    data = base_pack()
    words = {"hus": "h u s", "jag": ["j ag", "j a g"], "köpa": "k ö p e r", "inte": "i n t e"}
    data["sounds"] = {"features": {}, "words": words}
    assert validate_pack(load_pack(write_pack(tmp_path / "good", data))) == []
    data["sounds"]["words"] = {k: v for k, v in (words | change).items() if v}
    errors = validate_pack(load_pack(write_pack(tmp_path / "bad", data)))
    assert [e.code for e in errors] == [code]
