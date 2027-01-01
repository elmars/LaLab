"""Learning together over HTTP. What belongs to other people gets the same reply as what does not exist."""

from typing import Annotated, Any
from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Request
from pydantic import AfterValidator, BaseModel, Field

from ..access import MAX_USERNAME, Username, trusted_username, user_id
from ..api import QUIET, Person, SignedIn, needs_sign_in
from ..grading import MAX_ANSWER_LENGTH
from ..speaking import Recording, listen, public_feedback, remember
from ..speech.base import Feedback
from ..study import reported_exercises
from . import duels, pairs, week
from .overview import overview, people
from .rules import MAX_STAKE, MAX_TASKS, Kind, one_line, week_of

router = APIRouter(prefix="/api/together", dependencies=[needs_sign_in])
# Without a transaction around the whole request, because the speech service takes its time.
say_router = APIRouter(prefix="/api/together", dependencies=[Depends(trusted_username)])


def _person(text: str) -> str:
    if "\0" in text:
        raise ValueError("not a name")
    return text


def _stake(text: str) -> str:
    line = one_line(text)
    if not 0 < len(line) <= MAX_STAKE:
        raise ValueError(f"needs 1 to {MAX_STAKE} characters")
    return line


class Other(BaseModel):
    username: Annotated[str, Field(min_length=1, max_length=MAX_USERNAME), AfterValidator(_person)]


@router.get("")
def show(person: SignedIn) -> dict[str, Any]:
    return people(
        person.conn, person.id, person.pack.meta.id, person.now, person.today, person.speech.can_speak
    )


@router.post("/invite")
def invite(body: Other, person: SignedIn) -> dict[str, Any]:
    pairs.invite(person.conn, person.id, person.pack.meta.id, body.username, person.now)
    return show(person)


@router.post("/accept")
def accept(body: Other, person: SignedIn) -> dict[str, Any]:
    pairs.accept(person.conn, person.id, person.pack.meta.id, body.username, person.now)
    return show(person)


@router.post("/decline")
def decline(body: Other, person: SignedIn) -> dict[str, Any]:
    pairs.decline(person.conn, person.id, person.pack.meta.id, body.username)
    return show(person)


def _pair(person: Person, pair_id: UUID, *, lock: bool = False) -> pairs.Pair:
    return pairs.find_pair(person.conn, person.id, person.pack.meta.id, pair_id, lock=lock)


@router.get("/pairs/{pair_id}")
def show_pair(pair_id: UUID, person: SignedIn) -> dict[str, Any]:
    pair = _pair(person, pair_id)
    return overview(person.conn, person.id, pair, person.pack, person.speech, person.now, person.today)


@router.post("/pairs/{pair_id}/end")
def end(pair_id: UUID, person: SignedIn) -> dict[str, Any]:
    pairs.end(person.conn, person.id, person.pack.meta.id, pair_id)
    return show(person)


class Stake(BaseModel):
    text: Annotated[str, Field(max_length=MAX_ANSWER_LENGTH), AfterValidator(_stake)]


class Agreement(BaseModel):
    proposal: UUID


@router.post("/pairs/{pair_id}/stake")
def propose_stake(pair_id: UUID, body: Stake, person: SignedIn) -> dict[str, Any]:
    pair = _pair(person, pair_id, lock=True)
    week.propose(person.conn, person.id, pair, week_of(person.today), body.text)
    return show_pair(pair_id, person)


@router.post("/pairs/{pair_id}/stake/agree")
def agree_to_stake(pair_id: UUID, body: Agreement, person: SignedIn) -> dict[str, Any]:
    pair = _pair(person, pair_id, lock=True)
    week.agree(person.conn, person.id, pair, week_of(person.today), body.proposal, person.now)
    return show_pair(pair_id, person)


class Challenge(BaseModel):
    kind: Kind
    # Nothing that has to be heard. Holds for both, because both get the same.
    quiet: bool = False


@router.post("/pairs/{pair_id}/duels")
def challenge(pair_id: UUID, body: Challenge, person: SignedIn) -> dict[str, Any]:
    conn, pack, speech = person.conn, person.pack, person.speech
    pair = _pair(person, pair_id, lock=True)
    if body.kind == "voice" and not (speech.can_speak and pair.partner_speaks):
        raise HTTPException(409, "not both can be heard")
    hidden = reported_exercises(conn, pack.meta.id)
    sounds = QUIET if body.quiet else speech
    return show_duel(duels.start(conn, pair, person.id, body.kind, pack, hidden, sounds, person.now), person)


@router.get("/duels/{duel_id}")
def show_duel(duel_id: UUID, person: SignedIn) -> dict[str, Any]:
    duel = duels.find_duel(person.conn, person.id, person.pack.meta.id, duel_id, person.now)
    pair = _pair(person, duel.pair_id)
    return {**duel.public(), **duel.to_play(), "pair": str(pair.id), "partner": pair.partner_name}


class DuelAnswer(BaseModel):
    answer_id: UUID
    task: int = Field(ge=0, lt=MAX_TASKS)
    answer: str = Field(max_length=MAX_ANSWER_LENGTH)


@router.post("/duels/{duel_id}/answers")
def answer_duel(duel_id: UUID, body: DuelAnswer, person: SignedIn) -> dict[str, Any]:
    conn = person.conn
    duel = duels.find_duel(conn, person.id, person.pack.meta.id, duel_id, person.now, lock=True)
    return duels.answer_task(conn, duel, body.task, body.answer_id, body.answer, person.now, person.today)


@router.post("/duels/{duel_id}/stop")
def stop_duel(duel_id: UUID, person: SignedIn) -> dict[str, Any]:
    """Somebody is content with the best try so far."""
    conn = person.conn
    duel = duels.find_duel(conn, person.id, person.pack.meta.id, duel_id, person.now, lock=True)
    if duel.kind != "voice":
        raise HTTPException(422, "every task has to be answered")
    if not duel.done:
        duel.must_be_open()
        if duel.score is None:
            raise HTTPException(409, "one try at least")
        duels.finish(conn, duel, duel.score, person.now, person.today)
    return show_duel(duel_id, person)


@say_router.post("/say/{duel_id}")
def say_in_duel(
    request: Request, duel_id: UUID, answer_id: UUID, username: Username, audio: Recording
) -> dict[str, Any]:
    state = request.app.state
    pack_id = state.pack.meta.id
    with state.db.transaction() as conn:
        person = user_id(conn, username)
        duel = duels.find_duel(conn, person, pack_id, duel_id, state.now())
        if duel.kind != "voice":
            raise HTTPException(422, "nothing to say here")
        if known := duels.earlier_reply(conn, duel, answer_id):
            return known
        duel.must_be_open()
    word = duel.tasks[0]["word"]
    # A new version of the pack may have dropped the word since the duel began.
    known_word = word in state.pack.words
    feedback = listen(state, "word", word, audio) if known_word else Feedback("unavailable")
    if feedback.verdict in ("no_speech", "unavailable"):
        # Nothing was learnt about the speaker, so this was not a try.
        return {**public_feedback(state.pack, feedback, None), "final": False}
    with state.db.transaction() as conn:
        now = state.now()
        duel = duels.find_duel(conn, person, pack_id, duel_id, now, lock=True)
        if known := duels.earlier_reply(conn, duel, answer_id):
            return known
        duel.must_be_open()
        reply = public_feedback(state.pack, feedback, remember(conn, state, person, "word", word, feedback))
        points = reply["score"] or 0
        final = len(duel.points) + 1 == duel.size
        reply["final"] = final
        duels.save_answer(conn, duel, answer_id, points, reply)
        if final:
            duels.finish(conn, duel, max([*duel.points, points]), now, state.clock.learning_day(now))
        return reply
