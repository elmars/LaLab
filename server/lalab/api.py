"""The HTTP interface. Every route needs a signed-in person."""

import secrets
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime
from typing import Annotated, Any, Literal
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from psycopg.types.json import Jsonb
from pydantic import BaseModel, Field

from .db import Connection
from .exercises import ItemKey
from .grading import MAX_ANSWER_LENGTH, grade_text
from .pack import LanguagePack
from .scheduling import Memory, Outcome
from .session import WINDOW, Step, compose_session, pattern_status
from .text import normalise

PROXY_SECRET_HEADER = "X-LaLab-Proxy-Secret"  # noqa: S105 - the name, not the value
MAX_USERNAME = 150
TRIES = 2
# With only a few options, a second try would be a guess.
SINGLE_TRY = ("hear_meaning", "choice")
# A word counts as secure once it is expected to last this long.
SECURE_DAYS = 21


@dataclass(slots=True)
class Person:
    id: int
    username: str
    conn: Connection
    memory: Memory
    pack: LanguagePack
    now: datetime


def signed_in(request: Request) -> Iterator[Person]:
    state = request.app.state
    expected = state.settings.proxy_secret.get_secret_value()
    given = request.headers.get(PROXY_SECRET_HEADER, "")
    username = request.headers.get(state.settings.user_header, "").strip()
    trusted = secrets.compare_digest(given.encode(), expected.encode())
    if not trusted or not 0 < len(username) <= MAX_USERNAME:
        raise HTTPException(401, "not signed in")
    with state.db.transaction() as conn:
        row = conn.execute(
            """INSERT INTO users (username) VALUES (%s)
               ON CONFLICT (username) DO UPDATE SET username = excluded.username RETURNING id""",
            (username,),
        ).fetchone()
        memory = Memory(
            conn, row["id"], state.pack.meta.id, state.clock, speech_enabled=state.settings.speech_enabled
        )
        yield Person(row["id"], username, conn, memory, state.pack, state.now())


# Sign-in comes first, so that a stranger learns nothing from validation errors.
# "function" scope commits before the reply goes out: success is never reported for lost data.
_signed_in = Depends(signed_in, scope="function")
router = APIRouter(prefix="/api", dependencies=[_signed_in])
SignedIn = Annotated[Person, _signed_in]


@router.get("/me")
def me(person: SignedIn) -> dict[str, str]:
    meta = person.pack.meta
    return {
        "username": person.username,
        "language": meta.name,
        "locale": meta.locale,
        "distinct_letters": meta.distinct_letters,
    }


class SessionRequest(BaseModel):
    minutes: int = Field(default=20, ge=3, le=20)


@router.post("/session")
def start_session(body: SessionRequest, person: SignedIn) -> dict[str, Any]:
    hidden = {
        r["exercise_id"]
        for r in person.conn.execute(
            "SELECT DISTINCT exercise_id FROM reports WHERE pack = %s AND kind = 'content'",
            (person.pack.meta.id,),
        )
    }
    steps = compose_session(person.memory, person.pack, person.now, body.minutes, hidden=hidden)
    session_id = uuid4()
    person.conn.execute(
        """INSERT INTO sessions (id, user_id, pack, learning_day, created_at, steps)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (
            session_id,
            person.id,
            person.pack.meta.id,
            person.memory.clock.learning_day(person.now),
            person.now,
            Jsonb([s.to_dict() for s in steps]),
        ),
    )
    return {"id": str(session_id), "steps": [_public_step(person.pack, s) for s in steps]}


def _public_step(pack: LanguagePack, step: Step) -> dict[str, Any]:
    if step.exercise:
        return {"type": step.type, "new": step.new, "exercise": step.exercise.public()}
    if step.type == "rule":
        pattern = pack.grammar[step.card_id or ""]
        return {
            "type": step.type,
            "new": step.new,
            "rule": pattern.model_dump(include={"title", "rule", "contrast", "examples"}),
        }
    word = pack.words[step.card_id or ""]
    itself = normalise(word.text)
    example = next(
        (s for s in pack.sentences.values() if word.id in s.uses and normalise(s.text) != itself), None
    )
    return {
        "type": step.type,
        "new": step.new,
        "word": {
            "text": f"{word.article} {word.text}" if word.article else word.text,
            "meanings": word.meanings,
            "audio": word.audio and word.audio.model_dump(include={"file", "synthetic"}),
            "example": example
            and {"text": example.text, "translation": example.translation, "ai": example.source == "ai"},
        },
    }


class AnswerRequest(BaseModel):
    answer_id: UUID
    session_id: UUID
    step: int
    # Mistakes come back at the end of a session. Those extra rounds are practice, not a measurement.
    round: int = Field(default=0, ge=0, le=20)
    answer: str = Field(max_length=MAX_ANSWER_LENGTH)
    give_up: bool = False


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
    earlier = conn.execute(
        "SELECT final FROM attempts WHERE (session_id, step, round) = (%s, %s, %s)",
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
    if final and body.round == 0:
        if step.new:
            person.memory.introduce(exercise.item, person.now)
        first_try = grade.result == "correct" and not earlier
        outcome: Outcome = "correct" if first_try else "corrected" if solved else "wrong"
        person.memory.record_answer(exercise.item, outcome, body.answer_id, person.now, exercise.id)
    return response


@router.get("/audio/{name}")
def audio(name: str, person: SignedIn) -> FileResponse:
    # Only names that the pack itself mentions, so a request can never point anywhere else.
    path = person.pack.audio_file(name)
    if path is None:
        raise HTTPException(404, "no such recording")
    return FileResponse(path, headers={"Cache-Control": "private, max-age=86400"})


@router.get("/progress")
def progress(person: SignedIn) -> dict[str, Any]:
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
    return {"words": words, "grammar": grammar}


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
