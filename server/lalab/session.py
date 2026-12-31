"""Puts together what somebody practises today."""

import random
import re
from collections.abc import Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Any, Literal, Self

from .exercises import Exercise, ItemKey
from .pack import GrammarExercise, GrammarPattern, LanguagePack, Word
from .scheduling import Memory

NEW_WORDS_PER_DAY = 5
MAX_REVIEWS = 60
MIN_MINUTES_FOR_NEW = 12
FIRST_BLOCK = 4  # exercises on a new rule before it is mixed with others
MIXED_PER_SESSION = 3  # exercises per session until a pattern is mastered
WINDOW = 10
MASTERED = 8  # right at the first try, out of the last WINDOW
DAYS_BETWEEN_PATTERNS = 2
CHOICES = 4
SECONDS = {"intro": 10, "rule": 45, "word": 8, "grammar": 18}


@dataclass(frozen=True, slots=True)
class Step:
    type: Literal["intro", "rule", "exercise"]
    seconds: int
    new: bool = False
    exercise: Exercise | None = None
    card_id: str | None = None  # word of an intro, pattern of a rule

    def to_dict(self) -> dict[str, Any]:
        return {
            "type": self.type,
            "seconds": self.seconds,
            "new": self.new,
            "exercise": self.exercise and self.exercise.to_dict(),
            "card_id": self.card_id,
        }

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        exercise = data["exercise"] and Exercise.from_dict(data["exercise"])
        return cls(**data | {"exercise": exercise})


def compose_session(
    memory: Memory,
    pack: LanguagePack,
    now: datetime,
    minutes: int = 20,
    *,
    hidden: AbstractSet[str] = frozenset(),
    rng: random.Random | None = None,
) -> list[Step]:
    rng = rng or random.Random()  # noqa: S311 - shuffling, not security
    learner = _Learner(memory, pack, now, hidden)
    due = [s.item for s in memory.due(now) if learner.is_teachable(s.item)]
    words = [i for i in due if i.kind == "word"]
    settled = [i.id for i in due if i.kind == "grammar" and i.id not in learner.consolidating]

    new: list[Step] = []
    if minutes >= MIN_MINUTES_FOR_NEW and len(due) <= MAX_REVIEWS:
        pattern_id = learner.unlocked()
        new = learner.new_pattern(pack.grammar[pattern_id]) if pattern_id else learner.new_words(rng)

    budget = minutes * 60 - sum(s.seconds for s in new)
    grammar: list[list[Exercise]] = []
    for pattern_id, count in [(i, MIXED_PER_SESSION) for i in learner.consolidating] + [
        (i, 1) for i in settled
    ]:
        chosen = learner.pick(pack.grammar[pattern_id], count)[: budget // SECONDS["grammar"]]
        budget -= len(chosen) * SECONDS["grammar"]
        grammar.append(chosen)
    room = min(MAX_REVIEWS - sum(map(len, grammar)), budget // SECONDS["word"])
    reviews = [word_exercise(pack, pack.words[i.id], i.skill, rng) for i in words[: max(0, room)]]
    mixed = mix(reviews, grammar, rng)
    return [Step("exercise", SECONDS[e.kind], exercise=e) for e in mixed] + new


def grammar_unlocked(memory: Memory, pack: LanguagePack, now: datetime) -> str | None:
    """The next pattern to teach, if the previous one is settled and its words are known."""
    return _Learner(memory, pack, now, frozenset()).unlocked()


def pattern_status(memory: Memory, pack: LanguagePack, now: datetime) -> dict[str, str]:
    learner = _Learner(memory, pack, now, frozenset())
    return {
        p: "open"
        if p not in learner.patterns
        else "mastered"
        if p in learner.mastered
        else "parked"
        if p in learner.parked
        else "practising"
        for p in pack.grammar
    }


class _Learner:
    """What follows from the memory states for choosing exercises."""

    def __init__(self, memory: Memory, pack: LanguagePack, now: datetime, hidden: AbstractSet[str]) -> None:
        self.memory, self.pack, self.hidden = memory, pack, hidden
        self.today = memory.clock.learning_day(now)
        states = memory.states()
        self.known_words = {s.item.id for s in states if s.item.kind == "word"} & pack.words.keys()
        self.new_today = {
            s.item.id for s in states if s.item.kind == "word" and s.introduced_on == self.today
        }
        self.lesson = max((pack.words[w].lesson for w in self.known_words), default=1)
        self.patterns = {
            s.item.id: s for s in states if s.item.kind == "grammar" and s.item.id in pack.grammar
        }
        outcomes = {p: memory.recent_outcomes(ItemKey("grammar", p, "use"), WINDOW) for p in self.patterns}
        self.mastered = {
            p for p, last in outcomes.items() if len(last) == WINDOW and last.count("correct") >= MASTERED
        }
        self.parked = {p for p, last in outcomes.items() if self._is_parked(pack.grammar[p], last)}
        self.consolidating = [
            p for p in pack.grammar if p in self.patterns and p not in self.mastered | self.parked
        ]

    def _is_parked(self, pattern: GrammarPattern, last: Sequence[str]) -> bool:
        fallback = pattern.fallback
        if fallback is None or self.lesson > fallback.after_lesson or len(last) < WINDOW:
            return False
        return last.count("correct") / WINDOW < fallback.below

    def is_teachable(self, item: ItemKey) -> bool:
        if item.kind == "grammar":
            return item.id in self.pack.grammar and item.id not in self.parked
        return item.id in self.pack.words and f"word:{item.id}:{item.skill}" not in self.hidden

    def _usable(self, pattern: GrammarPattern) -> list[GrammarExercise]:
        return [
            e
            for e in pattern.exercises
            if not e.holdout and e.id not in self.hidden and e.uses <= self.known_words
        ]

    def pick(self, pattern: GrammarPattern, count: int) -> list[Exercise]:
        """Never used ones first, then those used longest ago."""
        used = self.memory.last_used_exercises(ItemKey("grammar", pattern.id, "use"))
        order = {exercise_id: n for n, exercise_id in enumerate(used, 1)}
        usable = sorted(self._usable(pattern), key=lambda e: order.get(e.id, 0))
        return [grammar_exercise(self.pack, pattern, e) for e in usable[:count]]

    def unlocked(self) -> str | None:
        following = next((g for g in self.pack.grammar.values() if g.id not in self.patterns), None)
        if following is None or following.lesson > self.lesson or self.consolidating:
            return None
        latest = max((s.introduced_on for s in self.patterns.values()), default=None)
        if latest and self.today - latest < timedelta(days=DAYS_BETWEEN_PATTERNS):
            return None
        return following.id if len(self._usable(following)) >= FIRST_BLOCK else None

    def new_pattern(self, pattern: GrammarPattern) -> list[Step]:
        block = self.pick(pattern, FIRST_BLOCK)
        rule = Step("rule", SECONDS["rule"], new=True, card_id=pattern.id)
        return [rule, *(Step("exercise", SECONDS["grammar"], new=True, exercise=e) for e in block)]

    def new_words(self, rng: random.Random) -> list[Step]:
        # Words may run at most one lesson ahead of the grammar.
        open_pattern = next(
            (g for g in self.pack.grammar.values() if g.id not in self.mastered | self.parked), None
        )
        last_lesson = open_pattern.lesson + 1 if open_pattern else None
        candidates = [
            w
            for w in self.pack.words.values()
            if w.id not in self.known_words
            and (last_lesson is None or w.lesson <= last_lesson)
            and self.is_teachable(ItemKey("word", w.id, "read"))
        ]
        chosen = candidates[: max(0, NEW_WORDS_PER_DAY - len(self.new_today))]
        intros = [Step("intro", SECONDS["intro"], new=True, card_id=w.id) for w in chosen]
        exercises = []
        for skill in ("hear", "read"):
            group = [word_exercise(self.pack, w, skill, rng) for w in chosen if skill == "read" or w.audio]
            rng.shuffle(group)
            exercises += [Step("exercise", SECONDS["word"], new=True, exercise=e) for e in group]
        return intros + exercises


def mix[T](words: Sequence[T], patterns: Sequence[Sequence[T]], rng: random.Random) -> list[T]:
    """Spreads patterns evenly, never putting one next to itself unless there is no other way."""
    buckets = [list(words), *(list(p) for p in patterns)]
    sizes = [max(1, len(b)) for b in buckets]
    result: list[T] = []
    last = 0
    while total := sum(map(len, buckets)):
        allowed = [i for i, b in enumerate(buckets) if b and (i == 0 or i != last)]
        if not allowed:
            allowed = [last]
        # A pattern that fills half of what is left has to go now, or it ends up next to itself.
        urgent = [i for i in allowed if i and 2 * len(buckets[i]) > total]
        last = urgent[0] if urgent else max(allowed, key=lambda i: (len(buckets[i]) / sizes[i], rng.random()))
        result.append(buckets[last].pop(0))
    return result


def grammar_exercise(pack: LanguagePack, pattern: GrammarPattern, source: GrammarExercise) -> Exercise:
    return Exercise(
        id=source.id,
        type=source.type,
        kind="grammar",
        item_id=pattern.id,
        skill="use",
        prompt=source.prompt,
        accept=source.accept,
        choices=_choices(pack, source),
        errors={e.answer: e.tag for e in source.errors},
        tag_messages=dict(pattern.tags),
        distinct_letters=pack.meta.distinct_letters,
    )


def _choices(pack: LanguagePack, source: GrammarExercise) -> tuple[str, ...]:
    if source.type == "order":
        return source.choices or _tiles(pack, source)
    # Authors tend to write the right answer first.
    shuffled = list(source.choices)
    random.Random(source.id).shuffle(shuffled)  # noqa: S311 - shuffling, not security
    return tuple(shuffled)


def _tiles(pack: LanguagePack, source: GrammarExercise) -> tuple[str, ...]:
    """The words of the answer in an order that is mixed, but the same each time."""
    words = [w for w in (re.sub(r"^[^\w]+|[^\w]+$", "", part) for part in source.accept[0].split()) if w]
    if words and words[0] not in pack.meta.names:
        # A capital letter would give away which word comes first.
        words[0] = words[0][:1].lower() + words[0][1:]
    mixed = sorted(words, key=str.casefold)
    rng = random.Random(source.id)  # noqa: S311 - shuffling, not security
    rng.shuffle(mixed)
    return tuple(mixed if mixed != words else reversed(mixed))


def word_exercise(pack: LanguagePack, word: Word, skill: str, rng: random.Random) -> Exercise:
    meaning = word.meanings[0]
    base: dict[str, Any] = {
        "id": f"word:{word.id}:{skill}",
        "kind": "word",
        "item_id": word.id,
        "skill": skill,
    }
    audio = word.audio.file if word.audio else None
    if skill == "hear":
        same_kind_first = sorted(pack.words.values(), key=lambda w: (w.pos != word.pos, rng.random()))
        others = dict.fromkeys(
            w.meanings[0] for w in same_kind_first if not set(w.meanings) & set(word.meanings)
        )
        choices = [meaning, *list(others)[: CHOICES - 1]]
        rng.shuffle(choices)
        return Exercise(
            **base, type="hear_meaning", prompt="", accept=(meaning,), choices=tuple(choices), audio=audio
        )
    if skill == "read":
        accept = (*word.meanings, *word.accept_meanings)
        if word.article:
            accept += tuple(f"{a} {m}" for a in pack.meta.base_articles for m in accept)
        return Exercise(**base, type="read_meaning", prompt=word.text, accept=accept, audio=audio)
    synonyms = [w for w in pack.words.values() if w.id != word.id and w.meanings[0] == meaning]
    accept = tuple(dict.fromkeys(_with_article(w, t) for w in (word, *synonyms) for t in (w.text, *w.accept)))
    # Another form of the same word is a mistake in grammar, however close the spelling is.
    errors = {a: "other_form" for form in word.forms for a in (form, _with_article(word, form))}
    if word.article:
        articles = {w.article for w in pack.words.values() if w.article} - {word.article}
        errors |= {word.text: "article_missing"} | {
            f"{a} {word.text}": "article_wrong" for a in sorted(articles)
        }
    return Exercise(
        **base,
        type="write_word" if skill == "write" else "say_word",
        prompt=meaning,
        accept=accept,
        errors={answer: tag for answer, tag in errors.items() if answer not in accept},
        distinct_letters=pack.meta.distinct_letters,
    )


def _with_article(word: Word, text: str) -> str:
    return f"{word.article} {text}" if word.article else text
