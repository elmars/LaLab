"""Loads a language pack and checks its content.

python -m lalab.pack packs/sv
"""

import argparse
import re
import sys
from collections import Counter, OrderedDict
from collections.abc import Iterable, Iterator, Mapping, Sequence
from pathlib import Path
from typing import Any, Literal, NamedTuple

import yaml
from pydantic import BaseModel, ConfigDict, Field, PrivateAttr

from .personal import TEMPLATE, Value, fill, is_plain
from .text import normalise, tokens

MIN_SENTENCES_PER_WORD = 2
MIN_EXERCISES = 12
MIN_HOLDOUTS = 2
MAX_RULE_WORDS = 60


class PackError(NamedTuple):
    file: str
    id: str
    code: str


class _Model(BaseModel):
    model_config = ConfigDict(extra="forbid", frozen=True)


class Sound(NamedTuple):
    """One sound of a word, as the letters that make it."""

    letters: str
    feature: str | None = None


# The words of an expression, each as a row of sounds.
Sounds = tuple[tuple[Sound, ...], ...]


class SoundFeature(_Model):
    """Something that people with this base language tend to get wrong, and what helps."""

    title: str
    tip: str


class Audio(_Model):
    file: str = Field(pattern=r"^[\w\-]+\.(mp3|m4a|wav|ogg)$")
    source: str
    licence: str
    synthetic: bool = False


class Word(_Model):
    id: str
    lesson: int = Field(ge=1)
    text: str
    pos: Literal["noun", "verb", "adjective", "other"]
    article: str | None = None
    meanings: tuple[str, ...] = Field(min_length=1)
    # Right as an answer, but not worth showing.
    accept_meanings: tuple[str, ...] = ()
    accept: tuple[str, ...] = ()
    forms: tuple[str, ...] = ()
    # How it is said, where that is not how it is written: "112" is three words.
    spoken: str | None = None
    audio: Audio | None = None

    @property
    def shown(self) -> str:
        return f"{self.article} {self.text}" if self.article else self.text


class _UsesWords(_Model):
    _uses: frozenset[str] = PrivateAttr(default=frozenset())
    _unknown: tuple[str, ...] = PrivateAttr(default=())

    @property
    def uses(self) -> frozenset[str]:
        """Ids of the words that occur in the text."""
        return self._uses


class Sentence(_UsesWords):
    id: str
    lesson: int = Field(ge=1)
    text: str
    translation: str
    source: Literal["native", "author", "ai"]
    checked_by: str | None = None
    audio: Audio | None = None


class Example(_Model):
    text: str
    translation: str


class KnownError(_Model):
    answer: str
    tag: str


class GrammarExercise(_UsesWords):
    id: str
    type: Literal["choice", "gap", "order", "transform", "translate"]
    prompt: str
    accept: tuple[str, ...] = Field(min_length=1)
    # The whole sentence, where the answer is only a part of it.
    sentence: str | None = None
    choices: tuple[str, ...] = ()
    errors: tuple[KnownError, ...] = ()
    holdout: bool = False


class Fallback(_Model):
    """Move on if a pattern does not stick, and come back to it after a later lesson."""

    below: float = Field(gt=0, lt=1)
    after_lesson: int = Field(ge=1)


class AboutQuestion(_Model):
    """A question to the learner. The answer appears in sentences from then on."""

    id: str = Field(pattern=r"^[a-z_]+$")
    after: tuple[str, ...] = ()  # words somebody has to know to understand it
    label: str
    question: str
    translation: str
    hint: str | None = None
    # The answer with a gap. With pronouns, one for each, because the sentence depends on it.
    frame: str | None = None
    frames: dict[str, str] = {}
    frame_translation: str
    default: str
    default_pronoun: str | None = None
    declinable: bool = True  # whether somebody may have nothing to answer

    @property
    def standard(self) -> Value:
        return Value(self.default, self.default_pronoun)

    def sentence(self, value: Value) -> str:
        frame = self.frames.get(value.pronoun or "") or self.frame or next(iter(self.frames.values()))
        return frame.replace("___", value.text)


class GrammarPattern(_Model):
    id: str
    lesson: int = Field(ge=1)
    title: str
    rule: str
    contrast: str | None = None
    examples: tuple[Example, ...] = Field(min_length=1)
    tags: dict[str, str] = {}
    fallback: Fallback | None = None
    exercises: tuple[GrammarExercise, ...]


class PackMeta(_Model):
    id: str = Field(pattern=r"^[a-z]{2,3}$")
    name: str
    locale: str
    base_language: str
    distinct_letters: str = ""
    # Articles of the base language, accepted in front of the meaning of a noun.
    base_articles: tuple[str, ...] = ()
    names: tuple[str, ...] = ()
    # An ending for the owner of something, which any noun or name can take.
    genitive: str = ""
    # The pronoun that asks for the second form in templates like "{friend:ein Freund|eine Freundin}".
    feminine: str = ""
    # What the pronouns mean, for the choice when somebody tells about a person.
    pronouns: dict[str, str] = {}
    # Levels of the Common European Framework, each with its last lesson, in order.
    levels: dict[str, int] = {}
    # Synthetic voices, the one for new words first.
    voices: tuple[str, ...] = ()


class LanguagePack:
    def __init__(
        self,
        meta: PackMeta,
        words: Iterable[Word],
        sentences: Iterable[Sentence] = (),
        grammar: Iterable[GrammarPattern] = (),
        path: Path | None = None,
        features: Mapping[str, SoundFeature] | None = None,
        sounds: Mapping[str, Sequence[Sounds]] | None = None,
        about: Iterable[AboutQuestion] = (),
        values: Mapping[str, Value] | None = None,
        source: "_Source | None" = None,
    ) -> None:
        self.meta = meta
        self.about = {q.id: q for q in about}
        self.values = dict(values or {})
        self._source = source
        self.features = dict(features or {})
        # Every way to say a word. Services and dictionaries differ in whether a silent letter counts.
        self.sounds = {word_id: tuple(ways) for word_id, ways in (sounds or {}).items()}
        self.path = path
        self._all_words, self._all_sentences = list(words), list(sentences)
        self._all_grammar = list(grammar)
        # Teaching order: by lesson, and within a lesson as written in the file.
        self.words = {w.id: w for w in sorted(self._all_words, key=lambda w: w.lesson)}
        self.sentences = {s.id: s for s in self._all_sentences}
        self.grammar = {g.id: g for g in sorted(self._all_grammar, key=lambda g: g.lesson)}
        self._forms, self._expressions = self._collect_forms()
        self._audio = {i.audio.file for i in (*self._all_words, *self._all_sentences) if i.audio}
        for sentence in self._all_sentences:
            self._link(sentence, sentence.text)
        for pattern in self._all_grammar:
            for exercise in pattern.exercises:
                self._link(exercise, exercise.sentence or exercise.accept[0])

    def has_exercise(self, exercise_id: str) -> bool:
        kind, _, rest = exercise_id.partition(":")
        if kind == "word":
            word_id, _, skill = rest.rpartition(":")
            return word_id in self.words and skill in ("hear", "read", "write", "say")
        return any(exercise_id == e.id for pattern in self.grammar.values() for e in pattern.exercises)

    def audio_file(self, name: str) -> Path | None:
        if self.path is None or name not in self._audio:
            return None
        file = self.path / "audio" / name
        return file if file.is_file() else None

    def spoken_text(self, kind: str, item_id: str) -> str | None:
        """What a voice should say, and what a learner is expected to say."""
        if kind == "word" and (word := self.words.get(item_id)):
            return word.spoken or word.shown
        if kind == "sentence" and (sentence := self.sentences.get(item_id)):
            return sentence.text
        if kind == "about" and item_id in self.about and (value := self.values.get(item_id)):
            return self.about[item_id].sentence(value)
        return None

    def personal(self, values: Mapping[str, Value]) -> "LanguagePack":
        """The same pack with somebody's own people and places in its sentences."""
        values = {key: value for key, value in values.items() if key in self.about}
        return self._source.fill(values) if self._source and values else self

    def personal_texts(self) -> dict[tuple[str, str], str]:
        """Everything that may contain something personal and can be said aloud."""
        sentences = {("sentence", s.id): s.text for s in self.sentences.values()}
        answers = {("about", key): self.about[key].sentence(value) for key, value in self.values.items()}
        return sentences | answers

    def _collect_forms(self) -> tuple[dict[str, set[str]], dict[tuple[str, ...], str]]:
        forms: dict[str, set[str]] = {token: set() for name in self.meta.names for token in tokens(name)}
        expressions = {}
        for word in self._all_words:
            if word.article:
                forms.setdefault(normalise(word.article), set())
            for form in (word.text, *word.accept, *word.forms):
                parts = tuple(tokens(form))
                if len(parts) > 1:
                    expressions[parts] = word.id
                else:
                    forms.setdefault(parts[0], set()).add(word.id)
        return forms, expressions

    def _link(self, item: _UsesWords, text: str) -> None:
        used, unknown = set(), []
        rest = tokens(text)
        while rest:
            # The longest expression first: "i dag" is a word of its own, not "i" and "dag".
            fitting = [e for e in self._expressions if tuple(rest[: len(e)]) == e]
            if fitting:
                longest = max(fitting, key=len)
                used.add(self._expressions[longest])
                rest = rest[len(longest) :]
                continue
            token = rest.pop(0)
            if token.isdigit():
                continue
            owner = token.removesuffix(self.meta.genitive)
            if token not in self._forms and owner in self._forms:
                token = owner
            if token not in self._forms:
                unknown.append(token)
            elif candidates := self._forms[token]:
                # The same form can belong to several words. The one taught first counts.
                used.add(min(candidates, key=lambda i: (self.words[i].lesson, i)))
        item._uses, item._unknown = frozenset(used), tuple(unknown)


def _read(path: Path) -> Any:
    with path.open(encoding="utf-8") as handle:
        return yaml.safe_load(handle)


def parse_sounds(ways: str | list[str]) -> tuple[Sounds, ...]:
    """Reads "h u=long_u s". "|" separates words, a list holds several ways to say the same."""
    return tuple(
        tuple(
            tuple(
                Sound(letters, feature or None)
                for letters, _, feature in (group.partition("=") for group in word.split())
            )
            for word in way.split("|")
        )
        for way in ([ways] if isinstance(ways, str) else ways)
    )


class _Source:
    """The files of a pack, with templates still in place."""

    KEEP = 32

    def __init__(self, path: Path) -> None:
        self.path = path
        sounds, about = path / "sounds.yaml", path / "about.yaml"
        self.speech = _read(sounds) if sounds.is_file() else {"features": {}, "words": {}}
        self.about = [AboutQuestion.model_validate(q) for q in (_read(about) if about.is_file() else [])]
        self.meta = PackMeta.model_validate(_read(path / "pack.yaml"))
        self.words = [Word.model_validate(w) for w in _read(path / "words.yaml") or []]
        self.sentences = _read(path / "sentences.yaml") or []
        self.grammar = [_read(f) for f in sorted((path / "grammar").glob("*.yaml"))]
        self._filled: OrderedDict[frozenset[tuple[str, Value]], LanguagePack] = OrderedDict()

    def fill(self, values: Mapping[str, Value]) -> LanguagePack:
        key = frozenset(values.items())
        if key in self._filled:
            self._filled.move_to_end(key)
            return self._filled[key]
        everything = {q.id: q.standard for q in self.about} | dict(values)
        names = dict.fromkeys(
            (*self.meta.names, *(part for v in everything.values() for part in v.text.split()))
        )
        pack = LanguagePack(
            self.meta.model_copy(update={"names": tuple(names)}),
            self.words,
            [Sentence.model_validate(s) for s in fill(self.sentences, everything, self.meta.feminine)],
            [GrammarPattern.model_validate(g) for g in fill(self.grammar, everything, self.meta.feminine)],
            self.path,
            {name: SoundFeature.model_validate(f) for name, f in self.speech["features"].items()},
            {word_id: parse_sounds(ways) for word_id, ways in self.speech["words"].items()},
            self.about,
            values,
            self,
        )
        self._filled[key] = pack
        while len(self._filled) > self.KEEP:
            self._filled.popitem(last=False)
        return pack


def load_pack(path: Path) -> LanguagePack:
    return _Source(path).fill({})


def validate_pack(pack: LanguagePack) -> list[PackError]:
    errors = [*_check_words(pack), *_check_sentences(pack), *_check_sounds(pack), *_check_about(pack)]
    for pattern in pack._all_grammar:
        errors.extend(PackError(f"grammar/{pattern.id}.yaml", *e) for e in _check_grammar(pack, pattern))
    return errors


def _duplicates(ids: Iterable[str]) -> Iterator[str]:
    yield from (key for key, count in Counter(ids).items() if count > 1)


def _vocabulary(pack: LanguagePack, item: _UsesWords, lesson: int) -> Iterator[str]:
    yield from (f"unknown_word: {token}" for token in item._unknown)
    late = sorted(i for i in item.uses if pack.words[i].lesson > lesson)
    yield from (f"word_not_taught_yet: {word_id}" for word_id in late)


def _check_words(pack: LanguagePack) -> Iterator[PackError]:
    file = "words.yaml"
    yield from (PackError(file, i, "duplicate_id") for i in _duplicates(w.id for w in pack._all_words))
    seen = Counter(word_id for s in pack.sentences.values() for word_id in s.uses)
    for word in pack.words.values():
        if word.pos == "noun" and not word.article:
            yield PackError(file, word.id, "noun_without_article")
        if seen[word.id] < MIN_SENTENCES_PER_WORD:
            yield PackError(file, word.id, "too_few_sentences")


def _check_sounds(pack: LanguagePack) -> Iterator[PackError]:
    file = "sounds.yaml"
    if not pack.sounds:
        return
    yield from (PackError(file, i, "unknown_word") for i in sorted(pack.sounds.keys() - pack.words.keys()))
    for word in pack.words.values():
        if not word.spoken and word.id not in pack.sounds:
            yield PackError(file, word.id, "word_without_sounds")
        for way in pack.sounds.get(word.id, ()):
            if " ".join("".join(s.letters for s in part) for part in way) != word.text:
                yield PackError(file, word.id, "sounds_do_not_spell_the_word")
            used = {s.feature for part in way for s in part if s.feature}
            for feature in sorted(used - pack.features.keys()):
                yield PackError(file, word.id, f"unknown_feature: {feature}")


def _check_about(pack: LanguagePack) -> Iterator[PackError]:
    file = "about.yaml"
    for question in pack.about.values():
        for word_id in question.after:
            if word_id not in pack.words:
                yield PackError(file, question.id, f"unknown_word: {word_id}")
        frames = [*question.frames.values(), *([question.frame] if question.frame else [])]
        if not frames or any("___" not in f for f in (*frames, question.frame_translation)):
            yield PackError(file, question.id, "frame_without_gap")
        if not is_plain(question.default):
            yield PackError(file, question.id, "default_not_plain")
        if question.frames and question.default_pronoun not in question.frames:
            yield PackError(file, question.id, "default_without_pronoun")
        for pronoun in question.frames:
            if pronoun not in pack.meta.pronouns:
                yield PackError(file, question.id, f"pronoun_not_explained: {pronoun}")
    texts = [(s.id, s.text + s.translation) for s in pack.sentences.values()]
    texts += [(g.id, g.model_dump_json()) for g in pack.grammar.values()]
    for item_id, text in texts:
        for match in TEMPLATE.finditer(text):
            yield PackError("templates", item_id, f"unknown_name: {match.group(1)}")


def _check_sentences(pack: LanguagePack) -> Iterator[PackError]:
    file = "sentences.yaml"
    yield from (PackError(file, i, "duplicate_id") for i in _duplicates(s.id for s in pack._all_sentences))
    for sentence in pack.sentences.values():
        if sentence.source == "ai" and not sentence.checked_by:
            yield PackError(file, sentence.id, "ai_text_not_checked")
        for code in _vocabulary(pack, sentence, sentence.lesson):
            yield PackError(file, sentence.id, code)


def _check_grammar(pack: LanguagePack, pattern: GrammarPattern) -> Iterator[tuple[str, str]]:
    yield from ((i, "duplicate_id") for i in _duplicates(e.id for e in pattern.exercises))
    holdouts = sum(e.holdout for e in pattern.exercises)
    if len(pattern.exercises) - holdouts < MIN_EXERCISES:
        yield pattern.id, "too_few_exercises"
    if holdouts < MIN_HOLDOUTS:
        yield pattern.id, "too_few_holdouts"
    if len(pattern.rule.split()) > MAX_RULE_WORDS:
        yield pattern.id, "rule_too_long"
    for exercise in pattern.exercises:
        accepted = {normalise(a) for a in exercise.accept}
        for code in _vocabulary(pack, exercise, pattern.lesson):
            yield exercise.id, code
        for error in exercise.errors:
            if error.tag not in pattern.tags:
                yield exercise.id, f"unknown_tag: {error.tag}"
            if normalise(error.answer) in accepted:
                yield exercise.id, "error_equals_answer"
        if exercise.type == "order" and not _fits_tiles(exercise):
            yield exercise.id, "not_possible_with_tiles"
        if exercise.type in ("gap", "choice") and not _fits_gap(exercise):
            yield exercise.id, "gap_does_not_fit"
        if exercise.type == "choice" and not accepted <= {normalise(c) for c in exercise.choices}:
            yield exercise.id, "answer_not_in_choices"


def _fits_tiles(exercise: GrammarExercise) -> bool:
    tiles = Counter(tokens(" ".join(exercise.choices) or exercise.accept[0]))
    answers = [*exercise.accept, *(e.answer for e in exercise.errors)]
    return all(Counter(tokens(a)) <= tiles for a in answers)


def _fits_gap(exercise: GrammarExercise) -> bool:
    """The prompt, without hints in brackets, has to end in the whole sentence once the gap is filled."""
    if "___" not in exercise.prompt:
        return exercise.type == "choice"
    filled = re.sub(r"\(.*?\)", "", exercise.prompt).replace("___", exercise.accept[0])
    return bool(exercise.sentence) and normalise(filled).endswith(normalise(exercise.sentence or ""))


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Check a language pack")
    parser.add_argument("path", type=Path)
    pack = load_pack(parser.parse_args(argv).path)
    errors = validate_pack(pack)
    for error in errors:
        print(f"{error.file}: {error.id}: {error.code}", file=sys.stderr)
    print(f"{len(pack.words)} words, {len(pack.sentences)} sentences, {len(pack.grammar)} patterns")
    return 1 if errors else 0


if __name__ == "__main__":
    sys.exit(main())
