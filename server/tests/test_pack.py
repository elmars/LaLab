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
