"""Listening to the synthetic voice, and being listened to.

These routes never keep a database transaction open while the speech service is thinking.
"""

import random
from collections.abc import Sequence
from typing import Annotated, Any, Literal
from urllib.parse import quote
from uuid import UUID, uuid4

from fastapi import APIRouter, Depends, HTTPException, Query, Request, Response
from psycopg.types.json import Jsonb

from .about import personal_pack
from .access import Username, may_record, trusted_username, user_id
from .db import Connection
from .pack import LanguagePack, Word
from .scheduling import Memory, Outcome
from .session import Speech, Step
from .speech.base import Feedback, SpeechUnavailable, expected_words
from .speech.quota import reserve
from .speech.service import evaluate
from .speech.voices import Take, VoiceLibrary

TRIES = 2
# A feature that is disputed more often than this is no longer judged.
MIN_VERDICTS = 10
MAX_DISPUTED = 0.2
PRACTICE_ITEMS = 20
STARTER_ITEMS = 10  # for somebody who has not learnt anything yet
SOLVED = ("pass", "unsure")

Kind = Literal["word", "sentence", "about"]
router = APIRouter(prefix="/api", dependencies=[Depends(trusted_username)])


async def recording(request: Request) -> bytes:
    if not may_record(request):
        raise HTTPException(403, "no recordings of this person")
    # Sign-in and the size have been checked before anything is read.
    return await request.body()


Recording = Annotated[bytes, Depends(recording)]


def voice_path(take: Take) -> str:
    return f"voice/{take.kind}/{quote(take.item_id)}?voice={take.voice}"


def speech_for(voices: VoiceLibrary, pack: LanguagePack, *, can_speak: bool) -> Speech:
    def sound(word: Word, rng: random.Random | None) -> str | None:
        if word.audio:
            return f"audio/{word.audio.file}"
        takes = [Take("word", word.id, n) for n in range(len(pack.meta.voices))]
        ready = [t for t in takes if voices.is_ready(t)]
        if not ready:
            return None
        return voice_path(rng.choice(ready) if rng else ready[0])

    return Speech(sound, can_speak)


@router.get("/voice/{kind}/{item_id}")
def voice(
    request: Request,
    kind: Kind,
    item_id: str,
    username: Username,
    voice: Annotated[int, Query(ge=0, le=9)] = 0,
    slow: bool = False,
) -> Response:
    state = request.app.state
    pack = None
    if kind != "word":
        with state.db.transaction() as conn:
            pack = personal_pack(conn, user_id(conn, username), state.pack)
    try:
        audio = state.voices.get(Take(kind, item_id, voice, slow), pack)
    except SpeechUnavailable:
        raise HTTPException(503, "the voice is not available right now") from None
    if audio is None:
        raise HTTPException(404, "no such recording")
    return Response(audio, media_type="audio/mpeg", headers={"Cache-Control": "private, max-age=604800"})


@router.post("/speech/{kind}/{item_id}")
def try_pronunciation(
    request: Request, kind: Kind, item_id: str, username: Username, audio: Recording
) -> dict[str, Any]:
    """Free practice: as often as somebody likes, without any effect on what comes back when."""
    state = request.app.state
    with state.db.transaction() as conn:
        person = user_id(conn, username)
        pack = personal_pack(conn, person, state.pack)
    if pack.spoken_text(kind, item_id) is None:
        raise HTTPException(404, "no such item")
    feedback = listen(state, kind, item_id, audio, pack)
    with state.db.transaction() as conn:
        result = remember(conn, state, person, kind, item_id, feedback)
    return public_feedback(state.pack, feedback, result)


@router.post("/answers/spoken")
def submit_spoken_answer(
    request: Request,
    username: Username,
    audio: Recording,
    answer_id: UUID,
    session_id: UUID,
    step: Annotated[int, Query(ge=0)],
    round: Annotated[int, Query(ge=0, le=20)] = 0,
) -> dict[str, Any]:
    state = request.app.state
    place = (session_id, step, round)
    with state.db.transaction() as conn:
        person = user_id(conn, username)
        exercise, known, _ = _open_step(conn, person, answer_id, place)
    if known:
        return known
    feedback = listen(state, "word", exercise.exercise.item_id, audio)
    if feedback.verdict in ("no_speech", "unavailable"):
        # Nothing was learnt about the learner, so this was not a try.
        return {**public_feedback(state.pack, feedback, None), "final": False}
    with state.db.transaction() as conn:
        exercise, known, earlier = _open_step(conn, person, answer_id, place)
        if known:
            return known
        return _finish(conn, state, person, exercise, feedback, earlier, answer_id, place)


def _open_step(
    conn: Connection, person: int, answer_id: UUID, place: tuple[UUID, int, int]
) -> tuple[Step, dict[str, Any] | None, list[str]]:
    session_id, number, _ = place
    session = conn.execute(
        "SELECT steps FROM sessions WHERE id = %s AND user_id = %s FOR UPDATE", (session_id, person)
    ).fetchone()
    if session is None:
        raise HTTPException(404, "no such session")
    if number >= len(session["steps"]):
        raise HTTPException(422, "no such step")
    step = Step.from_dict(session["steps"][number])
    if step.exercise is None or step.exercise.type != "say_word":
        raise HTTPException(422, "nothing to say here")
    known = conn.execute("SELECT * FROM attempts WHERE answer_id = %s", (answer_id,)).fetchone()
    if known:
        if (known["session_id"], known["step"], known["round"]) != place:
            raise HTTPException(409, "answer id already used")
        return step, known["response"], []
    earlier = conn.execute(
        "SELECT final, response FROM attempts WHERE (session_id, step, round) = (%s, %s, %s)", place
    ).fetchall()
    if any(a["final"] for a in earlier):
        raise HTTPException(409, "already answered")
    return step, None, [a["response"].get("verdict", "") for a in earlier]


def _finish(
    conn: Connection,
    state: Any,
    person: int,
    step: Step,
    feedback: Feedback,
    earlier: Sequence[str],
    answer_id: UUID,
    place: tuple[UUID, int, int],
) -> dict[str, Any]:
    exercise = step.exercise
    assert exercise is not None  # noqa: S101 - checked when the step was opened
    now = state.now()
    solved = feedback.verdict in SOLVED
    final = solved or len(earlier) + 1 >= TRIES
    result = remember(conn, state, person, "word", exercise.item_id, feedback)
    response = {**public_feedback(state.pack, feedback, result), "final": final}
    if final:
        response["solution"] = exercise.accept[0]
    conn.execute(
        """INSERT INTO attempts (answer_id, session_id, step, round, final, response)
           VALUES (%s, %s, %s, %s, %s, %s)""",
        (answer_id, *place, final, Jsonb(response)),
    )
    if final and place[2] == 0 and not step.practice:
        # Somebody who says the right word with an accent did remember it.
        remembered = solved or "deviates" in (feedback.verdict, *earlier)
        outcome: Outcome = "correct" if solved and not earlier else "corrected" if remembered else "wrong"
        memory = Memory(conn, person, state.pack.meta.id, state.clock, speech_enabled=True)
        memory.record_answer(exercise.item, outcome, answer_id, now, exercise.id)
    return response


def listen(
    state: Any, kind: str, item_id: str, audio: bytes, personal: LanguagePack | None = None
) -> Feedback:
    """Asks the speech service. Must be called without an open transaction."""
    pack: LanguagePack = personal or state.pack
    text = pack.spoken_text(kind, item_id) or ""
    word = pack.words.get(item_id) if kind == "word" else None
    article = word.article if word else None
    expected = expected_words(text, article, pack.sounds.get(item_id, ()) if word else ())
    with state.db.transaction() as conn:
        disputed = _disputed_features(conn, pack.meta.id)

    def budget(seconds: float) -> bool:
        # A transaction of its own, so that nobody waits for somebody else's recording.
        with state.db.transaction() as conn:
            return reserve(conn, seconds, state.settings.speech_monthly_seconds, state.now())

    return evaluate(state.assessor, audio, text, pack.meta.locale, expected, budget, disputed)


def _disputed_features(conn: Connection, pack: str) -> frozenset[str]:
    rows = conn.execute(
        """SELECT feature FROM speech_results WHERE pack = %s AND feature IS NOT NULL GROUP BY feature
           HAVING count(*) >= %s AND avg(disputed::int) > %s""",
        (pack, MIN_VERDICTS, MAX_DISPUTED),
    )
    return frozenset(r["feature"] for r in rows)


def remember(
    conn: Connection, state: Any, person: int, kind: str, item_id: str, feedback: Feedback
) -> UUID | None:
    if feedback.verdict in ("no_speech", "unavailable"):
        return None
    result = uuid4()
    conn.execute(
        """INSERT INTO speech_results (id, user_id, pack, item, verdict, score, feature, created_at)
           VALUES (%s, %s, %s, %s, %s, %s, %s, %s)""",
        (
            result,
            person,
            state.pack.meta.id,
            f"{kind}:{item_id}",
            feedback.verdict,
            feedback.score,
            feedback.weakness and feedback.weakness.feature,
            state.now(),
        ),
    )
    return result


def public_feedback(pack: LanguagePack, feedback: Feedback, result: UUID | None) -> dict[str, Any]:
    weakness = feedback.weakness
    feature = pack.features.get(weakness.feature) if weakness and weakness.feature else None
    return {
        "id": result and str(result),
        "verdict": feedback.verdict,
        "score": None if feedback.score is None else round(feedback.score),
        "words": [
            {"text": w.text, "sounds": [{"letters": s.letters, "mark": s.mark} for s in w.sounds]}
            for w in feedback.words
        ],
        "tip": weakness
        and {
            "word": weakness.word,
            "letters": weakness.letters,
            "missing": weakness.missing,
            "title": feature and feature.title,
            "text": feature and feature.tip,
        },
    }


@router.post("/speech-results/{result_id}/dispute", status_code=204)
def dispute(request: Request, result_id: UUID, username: Username) -> None:
    """Somebody thinks the verdict was wrong. Enough of these switch the verdict off."""
    with request.app.state.db.transaction() as conn:
        changed = conn.execute(
            "UPDATE speech_results SET disputed = true WHERE id = %s AND user_id = %s",
            (result_id, user_id(conn, username)),
        ).rowcount
    if not changed:
        raise HTTPException(404, "no such result")


@router.get("/practice")
def practice(request: Request, username: Username) -> dict[str, Any]:
    """What can be practised aloud: words met so far and their sentences, the weakest first."""
    state = request.app.state
    with state.db.transaction() as conn:
        person = user_id(conn, username)
        pack = personal_pack(conn, person, state.pack)
        memory = Memory(conn, person, pack.meta.id, state.clock)
        known = {s.item.id for s in memory.states() if s.item.kind == "word"}
        last = {
            r["item"]: r["score"] or 0
            for r in conn.execute(
                """SELECT DISTINCT ON (item) item, score FROM speech_results
                   WHERE user_id = %s AND pack = %s ORDER BY item, created_at DESC""",
                (person, pack.meta.id),
            )
        }
    words = [w for w in pack.words.values() if w.id in known] or list(pack.words.values())[:STARTER_ITEMS]
    ids = {w.id for w in words}
    sentences = [s for s in pack.sentences.values() if s.uses and s.uses <= ids]

    def item(kind: str, item_id: str, text: str, meaning: str) -> dict[str, Any]:
        path = voice_path(Take(kind, item_id))
        return {"kind": kind, "id": item_id, "text": text, "meaning": meaning, "audio": path,
                "score": last.get(f"{kind}:{item_id}")}  # fmt: skip

    def order(entry: dict[str, Any]) -> float:
        # What was never tried comes first, then the lowest score.
        return -1 if entry["score"] is None else entry["score"]

    return {
        "words": sorted((item("word", w.id, w.shown, w.meanings[0]) for w in words), key=order)[
            :PRACTICE_ITEMS
        ],
        "sentences": sorted((item("sentence", s.id, s.text, s.translation) for s in sentences), key=order)[
            :PRACTICE_ITEMS
        ],
    }
