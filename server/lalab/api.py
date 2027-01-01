"""The HTTP interface. Every route needs a signed-in person."""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from . import study
from .about import forget, known_values, open_questions, personal_pack, remember
from .access import Username, may_record, user_id
from .db import Connection
from .exercises import Exercise, ItemKey
from .grading import MAX_ANSWER_LENGTH, grade_text
from .pack import LanguagePack
from .personal import MAX_VALUE_LENGTH, Value, is_plain
from .scheduling import Memory, Outcome
from .session import WINDOW, Speech, Step, compose_session, current_lesson, level_of, pattern_status, renewed
from .speaking import speech_for, voice_path
from .speech.voices import Take
from .text import normalise
from .together.overview import waiting
from .together.pairs import remember_recordable

TRIES = 2
# With only a few options, a second try would be a guess.
SINGLE_TRY = ("hear_meaning", "choice")
# A word counts as secure once it is expected to last this long.
SECURE_DAYS = 21
QUIET = Speech(sound=lambda _word, _rng: None)


@dataclass(slots=True)
class Person:
    id: int
    username: str
    conn: Connection
    memory: Memory
    pack: LanguagePack
    now: datetime
    speech: Speech

    @property
    def today(self) -> date:
        return self.memory.clock.learning_day(self.now)


def signed_in(request: Request, username: Username) -> Iterator[Person]:
    state = request.app.state
    can_speak = state.assessor is not None and may_record(request)
    with state.db.transaction() as conn:
        person = user_id(conn, username)
        memory = Memory(conn, person, state.pack.meta.id, state.clock, speech_enabled=can_speak)
        speech = speech_for(state.voices, state.pack, can_speak=can_speak)
        pack = personal_pack(conn, person, state.pack)
        yield Person(person, username, conn, memory, pack, state.now(), speech)


# Sign-in comes first, so that a stranger learns nothing from validation errors.
# "function" scope commits before the reply goes out: success is never reported for lost data.
needs_sign_in = Depends(signed_in, scope="function")
router = APIRouter(prefix="/api", dependencies=[needs_sign_in])
SignedIn = Annotated[Person, needs_sign_in]


@router.get("/me")
def me(person: SignedIn, request: Request, *, quiet: bool = False) -> dict[str, Any]:
    remember_recordable(person.conn, person.id, may_record(request))
    meta = person.pack.meta
    today = study.summary(person.conn, person.id, meta.id, person.today)
    speaking = person.speech.can_speak
    return {
        "username": person.username,
        "language": meta.name,
        "locale": meta.locale,
        "distinct_letters": meta.distinct_letters,
        "speaking": speaking,
        "listening": person.speech.sound(next(iter(person.pack.words.values())), None) is not None,
        "name": name.text if (name := person.pack.values.get("name")) else person.username,
        "today": today,
        # Everything for today is done. Going on is always possible.
        "done": today["answers"] > 0 and not _compose(person, SessionRequest(quiet=quiet)),
        "together": {"waiting": waiting(person.conn, person.id, meta.id, person.now, person.today, speaking)},
    }


class TimeReport(BaseModel):
    visit: UUID
    seconds: int = Field(ge=0, le=study.MAX_VISIT)


@router.post("/time")
def report_time(body: TimeReport, person: SignedIn) -> dict[str, int]:
    study.record_time(person.conn, person.id, body.visit, person.today, body.seconds)
    return {"today": study.seconds_on(person.conn, person.id, person.today)}


class SessionRequest(BaseModel):
    minutes: int = Field(default=20, ge=3, le=20)
    extra: bool = False
    # Somebody is asleep, or on a train: nothing to say and nothing that has to be heard.
    quiet: bool = False


def _compose(person: Person, wanted: SessionRequest) -> list[Step]:
    pack, speech = person.pack, person.speech
    person.memory.catch_up("hear", (i for i, w in pack.words.items() if speech.sound(w, None)), person.now)
    if speech.can_speak:
        person.memory.catch_up("say", pack.words, person.now)
    hidden = study.reported_exercises(person.conn, pack.meta.id)
    known = {s.item.id for s in person.memory.states() if s.item.kind == "word"}
    return compose_session(
        person.memory,
        pack,
        person.now,
        wanted.minutes,
        hidden=hidden,
        speech=QUIET if wanted.quiet else speech,
        extra=wanted.extra,
        questions=open_questions(person.conn, person.id, pack, known, person.now),
    )


@router.post("/session")
def start_session(body: SessionRequest, person: SignedIn) -> dict[str, Any]:
    steps = _compose(person, body)
    session_id = uuid4()
    person.conn.execute(
        """INSERT INTO sessions (id, user_id, pack, learning_day, created_at, steps)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (
            session_id,
            person.id,
            person.pack.meta.id,
            person.today,
            person.now,
            Jsonb([s.to_dict() for s in steps]),
        ),
    )
    return {"id": str(session_id), "steps": [_public_step(person, s) for s in steps]}


def _public_step(person: Person, step: Step) -> dict[str, Any]:
    pack = person.pack
    if step.exercise:
        return {"type": step.type, "new": step.new, "exercise": step.exercise.public()}
    if step.type == "about":
        return {"type": step.type, "new": step.new, "question": _public_question(pack, step.card_id or "")}
    if step.type == "rule":
        pattern = pack.grammar[step.card_id or ""]
        return {
            "type": step.type,
            "new": step.new,
            "rule": pattern.model_dump(include={"title", "rule", "contrast", "examples"}),
        }
    word = pack.words[step.card_id or ""]
    itself = normalise(word.text)
    sound = person.speech.sound(word, None)
    example = next(
        (s for s in pack.sentences.values() if word.id in s.uses and normalise(s.text) != itself), None
    )
    return {
        "type": step.type,
        "new": step.new,
        "word": {
            "text": word.shown,
            "meanings": word.meanings,
            "audio": sound and {"path": sound, "synthetic": word.audio is None or word.audio.synthetic},
            "example": example
            and {"text": example.text, "translation": example.translation, "ai": example.source == "ai"},
        },
    }


def _public_question(pack: LanguagePack, key: str) -> dict[str, Any]:
    question = pack.about[key]
    return {
        "key": key,
        "label": question.label,
        "question": question.question,
        "translation": question.translation,
        "hint": question.hint,
        "frame": question.frame,
        "frames": question.frames,
        "pronouns": {p: pack.meta.pronouns.get(p, p) for p in question.frames},
        "frame_translation": question.frame_translation,
        "declinable": question.declinable,
    }


class AboutAnswer(BaseModel):
    """Exactly one of: a value, nothing to answer, not now."""

    value: str | None = Field(default=None, max_length=MAX_VALUE_LENGTH * 2)
    pronoun: str | None = Field(default=None, max_length=10)
    later: bool = False
    # Asked within this session, whose sentences then change right away.
    session_id: UUID | None = None


@router.get("/about")
def about(person: SignedIn) -> list[dict[str, Any]]:
    """Everything that somebody has told, in the order in which it was asked."""
    values = known_values(person.conn, person.id, person.pack.meta.id)
    return [
        _public_question(person.pack, key)
        | {"value": value.text, "pronoun": value.pronoun, "sentence": person.pack.about[key].sentence(value)}
        for key in person.pack.about
        if (value := values.get(key))
    ]


@router.put("/about/{key}")
def tell(key: str, body: AboutAnswer, person: SignedIn, request: Request) -> dict[str, Any]:
    question = person.pack.about.get(key)
    if question is None:
        raise HTTPException(404, "no such question")
    value = None
    if body.value is not None and not body.later:
        text = " ".join(body.value.split()).strip(".,!?")
        if not is_plain(text):
            raise HTTPException(422, "a name or a place, please")
        if question.frames and body.pronoun not in question.frames:
            raise HTTPException(422, "which pronoun?")
        value = Value(text, body.pronoun if question.frames else None)
    elif not body.later and not question.declinable:
        raise HTTPException(422, "an answer is needed")
    meta = person.pack.meta
    remember(person.conn, person.id, meta.id, key, value, person.now, later=body.later)
    _drop_old_recordings(person, request)
    person.pack = personal_pack(person.conn, person.id, request.app.state.pack)
    return {
        "steps": body.session_id and _personalise(person, body.session_id),
        "sentence": value and question.sentence(value),
        "audio": voice_path(Take("about", key)) if value and request.app.state.voices.enabled else None,
    }


@router.delete("/about/{key}", status_code=204)
def untell(key: str, person: SignedIn, request: Request) -> None:
    if not forget(person.conn, person.id, person.pack.meta.id, key):
        raise HTTPException(404, "nothing known")
    _drop_old_recordings(person, request)


def _personalise(person: Person, session_id: UUID) -> list[dict[str, Any]]:
    """Puts what somebody just told into the sentences that are still to come in this session."""
    session = person.conn.execute(
        "SELECT steps FROM sessions WHERE id = %s AND user_id = %s FOR UPDATE", (session_id, person.id)
    ).fetchone()
    if session is None:
        raise HTTPException(404, "no such session")
    attempts = person.conn.execute("SELECT DISTINCT step FROM attempts WHERE session_id = %s", (session_id,))
    begun = {a["step"] for a in attempts}
    steps = [Step.from_dict(s) for s in session["steps"]]
    steps = [s if n in begun else renewed(s, person.pack) for n, s in enumerate(steps)]
    person.conn.execute(
        "UPDATE sessions SET steps = %s WHERE id = %s", (Jsonb([s.to_dict() for s in steps]), session_id)
    )
    return [_public_step(person, s) for s in steps]


def _drop_old_recordings(person: Person, request: Request) -> None:
    state = request.app.state
    state.voices.forget(person.conn, person.pack, personal_pack(person.conn, person.id, state.pack))


class AnswerRequest(BaseModel):
    answer_id: UUID
    session_id: UUID
    step: int
    # Mistakes come back at the end of a session. Those extra rounds are practice, not a measurement.
    round: int = Field(default=0, ge=0, le=20)
    answer: str = Field(max_length=MAX_ANSWER_LENGTH)
    give_up: bool = False
    # Written although the exercise asks to say it.
    typed: bool = False


@router.post("/answers")
def submit_answer(body: AnswerRequest, person: SignedIn) -> dict[str, Any]:
    conn = person.conn
    session = conn.execute(
        "SELECT steps FROM sessions WHERE id = %s AND user_id = %s FOR UPDATE", (body.session_id, person.id)
    ).fetchone()
    if session is None:
        raise HTTPException(404, "no such session")
    known = conn.execute("SELECT * FROM attempts WHERE answer_id = %s", (body.answer_id,)).fetchone()
    if known:
        if (known["session_id"], known["step"], known["round"]) != (body.session_id, body.step, body.round):
            raise HTTPException(409, "answer id already used")
        return known["response"]
    if not 0 <= body.step < len(session["steps"]):
        raise HTTPException(422, "no such step")
    step = Step.from_dict(session["steps"][body.step])
    exercise = step.exercise
    if exercise is None:
        raise HTTPException(422, "nothing to answer here")
    if exercise.type == "say_word" and not (body.give_up or body.typed):
        raise HTTPException(422, "this one has to be said")
    earlier = conn.execute(
        "SELECT final, response FROM attempts WHERE (session_id, step, round) = (%s, %s, %s)",
        (body.session_id, body.step, body.round),
    ).fetchall()
    if any(a["final"] for a in earlier):
        raise HTTPException(409, "already answered")

    grade = grade_text(body.answer, exercise)
    solved = grade.result in ("correct", "typo")
    tries = 1 if exercise.type in SINGLE_TRY else TRIES
    final = solved or body.give_up or len(earlier) + 1 >= tries
    response = {
        "result": grade.result,
        "final": final,
        "message": grade.message,
        "tag": grade.tag,
        "hint_index": None if solved else grade.hint_index,
        "solution": exercise.accept[0] if final else None,
        "rule": person.pack.grammar[exercise.item_id].rule
        if final and not solved and exercise.kind == "grammar"
        else None,
    }
    conn.execute(
        """INSERT INTO attempts (answer_id, session_id, step, round, final, response)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (body.answer_id, body.session_id, body.step, body.round, final, Jsonb(response)),
    )
    if final and body.round == 0 and not step.practice:
        if step.new:
            person.memory.introduce(exercise.item, person.now)
        item = _what_was_practised(person, exercise, [a["response"] for a in earlier], typed=body.typed)
        first_try = grade.result == "correct" and not earlier
        outcome: Outcome = "correct" if first_try else "corrected" if solved else "wrong"
        if item:
            exercise_id = exercise.id if item == exercise.item else ":".join(item)
            person.memory.record_answer(item, outcome, body.answer_id, person.now, exercise_id)
    return response


def _what_was_practised(
    person: Person, exercise: Exercise, earlier: list[dict[str, Any]], *, typed: bool
) -> ItemKey | None:
    """Writing a word instead of saying it is writing. Saying it stays due for another day."""
    if exercise.type != "say_word" or not typed:
        return exercise.item
    # Once it was said aloud, the page has shown the word. Copying it proves nothing.
    if any("verdict" in response for response in earlier):
        return None
    writing = ItemKey("word", exercise.item_id, "write")
    return writing if any(s.item == writing for s in person.memory.states()) else None


@router.get("/audio/{name}")
def audio(name: str, person: SignedIn) -> FileResponse:
    # Only names that the pack itself mentions, so a request can never point anywhere else.
    path = person.pack.audio_file(name)
    if path is None:
        raise HTTPException(404, "no such recording")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=86400"})


@router.get("/progress")
def progress(person: SignedIn) -> dict[str, Any]:
    lesson, met, size = current_lesson(person.memory, person.pack)
    days = person.conn.execute(
        "SELECT count(DISTINCT learning_day) AS n FROM answers WHERE user_id = %s AND pack = %s",
        (person.id, person.pack.meta.id),
    ).fetchone()
    words = {skill: {"met": 0, "secure": 0} for skill in ("hear", "read", "write", "say")}
    for row in person.conn.execute(
        """SELECT skill, count(*) AS met,
                  count(*) FILTER (WHERE (card->>'stability')::float >= %s) AS secure
           FROM item_state WHERE user_id = %s AND pack = %s AND kind = 'word' GROUP BY skill""",
        (SECURE_DAYS, person.id, person.pack.meta.id),
    ):
        words[row["skill"]] = {"met": row["met"], "secure": row["secure"]}
    status = pattern_status(person.memory, person.pack, person.now)
    grammar = []
    for pattern in person.pack.grammar.values():
        last = person.memory.recent_outcomes(ItemKey("grammar", pattern.id, "use"), WINDOW)
        grammar.append(
            {
                "id": pattern.id,
                "title": pattern.title,
                "lesson": pattern.lesson,
                "status": status[pattern.id],
                "right": last.count("correct"),
                "of": len(last),
            }
        )
    return {
        "today": study.summary(person.conn, person.id, person.pack.meta.id, person.today),
        "days": days["n"] if days else 0,
        "lesson": {"number": lesson, "met": met, "size": size},
        "level": level_of(person.pack, lesson),
        "words": words,
        "grammar": grammar,
    }


class Report(BaseModel):
    kind: Literal["content", "pronunciation"]
    exercise_id: str = Field(max_length=100)
    note: str = Field(default="", max_length=500)


@router.post("/reports", status_code=204)
def report(body: Report, person: SignedIn) -> None:
    if not person.pack.has_exercise(body.exercise_id):
        raise HTTPException(404, "no such exercise")
    person.conn.execute(
        "INSERT INTO reports (user_id, pack, kind, exercise_id, note) VALUES (%s, %s, %s, %s, %s)",
        (person.id, person.pack.meta.id, body.kind, body.exercise_id, body.note),
    )
