"""Saying words in a session and in free practice, learning time, and going on after the day's portion."""

import io
import math
import struct
import uuid
import wave
from datetime import timedelta

import pytest
from conftest import NOW
from fastapi.testclient import TestClient
from packs import base_pack, write_pack
from test_api import Person, headers

from lalab.app import create_app
from lalab.config import Settings
from lalab.speech.base import Assessment, SpeechUnavailable, WordScore
from lalab.speech.voices import VoiceLibrary


def tone(volume=0.3):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(16000)
        samples = (int(volume * 32767 * math.sin(n / 16000 * 300 * math.tau)) for n in range(16000))
        out.writeframes(b"".join(struct.pack("<h", s) for s in samples))
    return buffer.getvalue()


def scores(*sounds, article=95, text="hus", accuracy=90):
    return Assessment((WordScore("ett", article, "None", ()), WordScore(text, accuracy, "None", sounds)))


PERFECT, WEAK_U, OTHER_WORD = scores(95, 95, 95), scores(95, 20, 95), scores(10, 10, 10, accuracy=10)


class Ear:
    """Plays the speech service: gives the scripted answers one after another."""

    def __init__(self):
        self.script, self.references = [], []

    def assess(self, wav, reference, locale):
        self.references.append((reference, locale))
        result = self.script.pop(0)
        if isinstance(result, Exception):
            raise result
        return result


class Mouth:
    def say(self, text, locale, voice, *, slow=False):
        return f"{text}|{voice}|{slow}".encode()


@pytest.fixture
def spoken_pack(pack_path):
    data = base_pack()
    data["meta"]["voices"] = ["one", "two"]
    data["sounds"] = {
        "features": {"long_u": {"title": "u", "tip": "Lippen nach vorn."}},
        "words": {"hus": "h u=long_u s", "jag": "j ag", "köpa": "k ö p e r", "inte": "i n t e"},
    }
    return write_pack(pack_path, data)


@pytest.fixture
def app(settings, spoken_pack):
    app = create_app(settings)
    app.state.now = lambda: NOW
    app.state.assessor = Ear()
    app.state.voices = VoiceLibrary(app.state.db, app.state.pack, Mouth(), pause=0.0001)
    return app


@pytest.fixture
def http(app):
    with TestClient(app) as client:
        app.state.voices._thread.join(5)
        yield client


@pytest.fixture
def anna(http):
    return Person(http, "anna")


@pytest.fixture
def ear(app):
    return app.state.assessor


def play(person, session, wrong=()):
    """Answers everything except what has to be said."""
    answers = {"hus": "Haus", "jag": "ich", "köpa": "kaufen", "inte": "nicht"}
    written = {"hus": "ett hus", "jag": "jag", "köpa": "köper", "inte": "inte"}
    for n, step in enumerate(session["steps"]):
        exercise = step.get("exercise")
        if not exercise or exercise["type"] == "say_word":
            continue
        _, word, skill = exercise["id"].split(":") if exercise["kind"] == "word" else ("", "", "")
        text = {"write": written.get(word)}.get(skill, answers.get(word, "Jag köper inte huset"))
        reply = person.answer(session, n, "falsch" if word in wrong else text)
        assert reply.status_code == 200, reply.text


def say(person, session, step, audio=None, answer_id=None, **extra):
    query = {"answer_id": str(answer_id or uuid.uuid4()), "session_id": session["id"], "step": step, **extra}
    return person.client.post(
        "/api/answers/spoken", params=query, content=audio or tone(), headers=person.headers
    )


def try_out(person, item="word/hus", audio=None):
    return person.client.post(f"/api/speech/{item}", content=audio or tone(), headers=person.headers)


@pytest.fixture
def speaking(anna):
    """A session in which Anna has to say "ett hus", and the number of that step."""
    play(anna, anna.session())
    session = anna.session()
    ids = [s.get("exercise", {}).get("id") for s in session["steps"]]
    return session, ids.index("word:hus:say")


def say_state(app, word="hus"):
    with app.state.db.transaction() as conn:
        return conn.execute(
            "SELECT last_scheduled_on, due FROM item_state WHERE item_id = %s AND skill = 'say'", (word,)
        ).fetchone()


def outcomes(app, skill="say"):
    with app.state.db.transaction() as conn:
        rows = conn.execute("SELECT outcome FROM answers WHERE skill = %s ORDER BY seq", (skill,))
        return [r["outcome"] for r in rows]


# --- in a session ------------------------------------------------------------------------------


def test_new_words_are_heard_and_later_said(anna):
    session = anna.session()
    word = session["steps"][0]["word"]
    assert word["audio"] == {"path": "voice/word/hus?voice=0", "synthetic": True}
    assert anna.get(f"/api/{word['audio']['path']}").content == b"ett hus|one|False"
    types = [s["exercise"]["type"] for s in session["steps"] if "exercise" in s]
    assert types == ["hear_meaning"] * 4 + ["read_meaning"] * 4


def test_the_exercise_shows_the_meaning_only(speaking):
    session, step = speaking
    exercise = session["steps"][step]["exercise"]
    assert (exercise["type"], exercise["prompt"]) == ("say_word", "Haus")


def test_said_right_at_once(app, anna, ear, speaking):
    ear.script = [PERFECT]
    reply = say(anna, *speaking).json()
    assert (reply["verdict"], reply["final"], reply["solution"]) == ("pass", True, "ett hus")
    assert ear.references == [("ett hus", "sv-SE")]
    assert outcomes(app) == ["correct"]
    assert say_state(app)["due"] > NOW + timedelta(days=1)


def test_an_accent_gets_one_tip_and_a_second_try(app, anna, ear, speaking):
    ear.script = [WEAK_U, WEAK_U]
    reply = say(anna, *speaking).json()
    assert (reply["verdict"], reply["final"]) == ("deviates", False)
    assert reply["tip"] == {
        "word": "hus", "letters": "u", "missing": False, "title": "u", "text": "Lippen nach vorn.",
    }  # fmt: skip
    assert reply["words"][1]["sounds"][1] == {"letters": "u", "mark": "weak"}
    assert outcomes(app) == []
    assert say(anna, *speaking).json()["final"]
    assert outcomes(app) == ["corrected"], "the word was remembered, only the sound was off"
    assert say(anna, *speaking).status_code == 409


def test_another_word_does_not_give_the_answer_away(app, anna, ear, speaking):
    ear.script = [OTHER_WORD, OTHER_WORD]
    reply = say(anna, *speaking).json()
    assert reply["verdict"] == "not_recognised"
    assert "hus" not in str(reply)
    assert say(anna, *speaking).json()["solution"] == "ett hus"
    assert outcomes(app) == ["wrong"]


@pytest.mark.parametrize(
    ("audio", "script", "verdict"),
    [
        (tone(0), [], "no_speech"),
        (b"noise", [], "no_speech"),
        (None, [SpeechUnavailable("x")], "unavailable"),
    ],
)
def test_silence_and_failures_are_not_a_try(app, anna, ear, speaking, audio, script, verdict):
    ear.script = script
    for _ in range(3):
        ear.script = list(script)
        reply = say(anna, *speaking, audio=audio).json()
        assert (reply["verdict"], reply["final"]) == (verdict, False)
    ear.script = [PERFECT]
    assert say(anna, *speaking).json()["final"]
    assert outcomes(app) == ["correct"]


def test_the_same_recording_twice_counts_once(app, anna, ear, speaking):
    ear.script = [WEAK_U]
    answer_id = uuid.uuid4()
    first = say(anna, *speaking, answer_id=answer_id).json()
    assert say(anna, *speaking, answer_id=answer_id).json() == first
    assert len(ear.references) == 1


def test_giving_up_works_without_a_microphone(app, anna, speaking):
    session, step = speaking
    assert anna.answer(session, step, "ett hus").status_code == 422, "typing is not speaking"
    reply = anna.answer(session, step, "", give_up=True).json()
    assert (reply["final"], reply["solution"]) == (True, "ett hus")
    assert outcomes(app) == ["wrong"]


def test_a_word_can_be_written_instead(app, anna, speaking):
    session, step = speaking
    due = say_state(app)
    written = len(outcomes(app, "write"))
    reply = anna.answer(session, step, "falsch", typed=True).json()
    assert (reply["final"], reply["solution"]) == (False, None)
    reply = anna.answer(session, step, "ett hus", typed=True).json()
    assert (reply["result"], reply["final"]) == ("correct", True)
    assert (outcomes(app), say_state(app)) == ([], due), "saying it stays due"
    assert outcomes(app, "write")[written:] == ["corrected"]
    assert anna.answer(session, step, "ett hus", typed=True).status_code == 409


def test_copying_the_word_after_saying_it_proves_nothing(app, anna, ear, speaking):
    ear.script = [WEAK_U]
    written = outcomes(app, "write")
    say(anna, *speaking)
    assert anna.answer(*speaking, "ett hus", typed=True).json()["final"]
    assert (outcomes(app), outcomes(app, "write")) == ([], written)


def test_quiet_sessions_need_no_voice_and_no_ear(app, anna, speaking):
    def skills(**how):
        return {s["exercise"]["skill"] for s in anna.session(**how)["steps"] if "exercise" in s}

    assert "say" in skills()
    quiet = anna.session(quiet=True, extra=True)
    exercises = [s["exercise"] for s in quiet["steps"] if "exercise" in s]
    assert exercises
    assert {e["skill"] for e in exercises} <= {"read", "write", "use"}
    assert all(e["audio"] is None for e in exercises)


def test_a_quiet_day_can_be_done(anna, speaking):
    play(anna, speaking[0])
    while (session := anna.session(quiet=True))["steps"]:
        play(anna, session)
    assert anna.get("/api/me?quiet=true").json()["done"] is True
    assert anna.get("/api/me").json()["done"] is False, "there is still something to say"


def test_new_words_met_in_silence_are_heard_later(app, http):
    clara = Person(http, "clara")
    session = clara.session(quiet=True)
    assert {s["exercise"]["skill"] for s in session["steps"] if "exercise" in s} == {"read"}
    play(clara, session)
    later = {s["exercise"]["skill"] for s in clara.session()["steps"] if "exercise" in s}
    assert {"hear", "say"} <= later


def test_nobody_answers_for_somebody_else(http, ear, speaking):
    ear.script = [PERFECT]
    assert say(Person(http, "ben"), *speaking).status_code == 404


def test_only_speaking_exercises_take_a_recording(anna, ear):
    session = anna.session()
    step = next(i for i, s in enumerate(session["steps"]) if "exercise" in s)
    assert say(anna, session, step).status_code == 422
    assert say(anna, session, 99).status_code == 422
    assert ear.references == []


def test_words_learnt_before_there_was_a_voice_catch_up(settings, spoken_pack, app, ear):
    silent = create_app(settings)
    silent.state.now = lambda: NOW
    with TestClient(silent) as client:
        anna = Person(client, "anna")
        play(anna, anna.session())
        assert anna.get("/api/me").json()["speaking"] is False
    app.state.now = lambda: NOW + timedelta(days=1)
    with TestClient(app) as client:
        app.state.voices._thread.join(5)
        anna = Person(client, "anna")
        skills = {s["exercise"]["skill"] for s in anna.session()["steps"] if "exercise" in s}
        assert {"hear", "say"} <= skills
        assert anna.get("/api/me").json()["today"]["new_words"] == 0


def test_saying_a_word_ahead_of_time_changes_nothing(app, anna, ear, speaking):
    ear.script = [PERFECT] * 20
    session, _ = speaking
    for n, step in enumerate(session["steps"]):
        if step.get("exercise", {}).get("type") == "say_word":
            say(anna, session, n)
    before, count = say_state(app), len(outcomes(app))
    with app.state.db.transaction() as conn:
        conn.execute("UPDATE item_state SET due = %s WHERE skill <> 'say'", (NOW + timedelta(days=90),))
    more = anna.session(extra=True)
    ids = [s.get("exercise", {}).get("id") for s in more["steps"]]
    ear.script = [OTHER_WORD] * 2
    say(anna, more, ids.index("word:hus:say"))
    assert say(anna, more, ids.index("word:hus:say")).json()["final"]
    assert (say_state(app), len(outcomes(app))) == (before, count)


def test_only_words_that_stuck_have_to_be_said(app, anna):
    session = anna.session()
    play(anna, session, wrong=("hus",))
    exercises = [s["exercise"] for s in anna.session()["steps"] if "exercise" in s]
    said = {e["id"] for e in exercises if e["skill"] == "say"}
    assert said == {"word:jag:say", "word:köpa:say", "word:inte:say"}


def test_without_a_key_nothing_has_to_be_said(app, http, anna, speaking):
    app.state.assessor = None
    assert all(s.get("exercise", {}).get("type") != "say_word" for s in anna.session()["steps"])


# --- free practice -----------------------------------------------------------------------------


def test_practice_has_no_effect_on_memory(app, anna, ear, speaking):
    before = say_state(app)
    ear.script = [WEAK_U, PERFECT]
    assert try_out(anna).json()["verdict"] == "deviates"
    assert try_out(anna).json()["score"] == 90
    assert (say_state(app), outcomes(app)) == (before, [])


def test_what_is_hardest_comes_first(anna, ear, speaking):
    ear.script = [PERFECT, Assessment((WordScore("jag", 30, "None", (90, 10)),))]
    assert [w["id"] for w in anna.get("/api/practice").json()["words"]] == ["hus", "jag", "köpa", "inte"]
    try_out(anna, "word/hus")
    try_out(anna, "word/jag")
    words = anna.get("/api/practice").json()["words"]
    assert [(w["id"], w["score"]) for w in words] == [
        ("köpa", None),
        ("inte", None),
        ("jag", 30),
        ("hus", 90),
    ]


def test_beginners_can_practise_too(anna):
    practice = anna.get("/api/practice").json()
    assert practice["words"][0] == {
        "kind": "word", "id": "hus", "text": "ett hus", "meaning": "Haus",
        "audio": "voice/word/hus?voice=0", "score": None,
    }  # fmt: skip


def test_sentences_can_be_said_as_well(anna, ear):
    ear.script = [Assessment(tuple(WordScore(w, 90, "None", ()) for w in ("jag", "köper", "inte", "huset")))]
    reply = try_out(anna, "sentence/s1").json()
    assert reply["verdict"] == "pass"
    assert [w["text"] for w in reply["words"]] == ["Jag", "köper", "inte", "huset"]


def test_unknown_items_and_voices(anna):
    assert try_out(anna, "word/nope").status_code == 404
    assert anna.get("/api/voice/word/nope").status_code == 404
    assert anna.get("/api/voice/word/hus?voice=7").status_code == 404
    assert anna.get("/api/voice/word/k%C3%B6pa?slow=true").content == "köper|one|True".encode()


def test_a_recording_may_be_large_but_not_huge(anna):
    assert try_out(anna, audio=b"x" * 200_000).json()["verdict"] == "no_speech"
    assert try_out(anna, audio=b"x" * 5_000_000).status_code == 413


def test_the_monthly_limit_holds(app, anna, ear):
    app.state.settings.speech_monthly_seconds = 1
    ear.script = [PERFECT]
    assert try_out(anna).json()["verdict"] == "pass"
    assert try_out(anna).json()["verdict"] == "unavailable"
    assert len(ear.references) == 1


def test_verdicts_that_are_often_disputed_are_switched_off(anna, http, ear):
    ear.script = [WEAK_U] * 12
    results = [try_out(anna).json() for _ in range(10)]
    for result in results[:2]:
        assert anna.post(f"/api/speech-results/{result['id']}/dispute").status_code == 204
    assert try_out(anna).json()["verdict"] == "deviates", "two of ten are not enough"
    anna.post(f"/api/speech-results/{results[2]['id']}/dispute")
    reply = try_out(anna).json()
    assert (reply["verdict"], reply["words"][1]["sounds"][1]["mark"]) == ("pass", "unclear")
    other = Person(http, "ben")
    assert other.post(f"/api/speech-results/{results[5]['id']}/dispute").status_code == 404


def test_recordings_are_not_kept(app, anna, ear):
    ear.script = [PERFECT]
    try_out(anna)
    with app.state.db.transaction() as conn:
        rows = conn.execute("SELECT key FROM voice_cache WHERE audio = %s", (tone(),)).fetchall()
        columns = conn.execute(
            """SELECT table_name FROM information_schema.columns
               WHERE data_type = 'bytea' AND table_schema = current_schema()"""
        ).fetchall()
    assert rows == []
    assert [c["table_name"] for c in columns] == ["voice_cache"]


# --- time and the rest of the day --------------------------------------------------------------


def test_learning_time_adds_up(app, anna, http):
    visit, other = str(uuid.uuid4()), str(uuid.uuid4())
    assert anna.post("/api/time", visit=visit, seconds=40).json() == {"today": 40}
    assert anna.post("/api/time", visit=visit, seconds=70).json() == {"today": 70}
    assert anna.post("/api/time", visit=visit, seconds=70).json() == {"today": 70}, "sent twice"
    assert anna.post("/api/time", visit=visit, seconds=40).json() == {"today": 70}, "arrived late"
    assert anna.post("/api/time", visit=other, seconds=5).json() == {"today": 75}
    ben = Person(http, "ben")
    assert ben.post("/api/time", visit=visit, seconds=9999).json() == {"today": 0}
    assert anna.get("/api/me").json()["today"]["seconds"] == 75
    app.state.now = lambda: NOW + timedelta(days=1)
    assert anna.get("/api/me").json()["today"]["seconds"] == 0
    assert anna.post("/api/time", visit=visit, seconds=100).json() == {"today": 30}, "past the night"
    assert anna.post("/api/time", visit=visit, seconds=110).json() == {"today": 40}


def test_nonsense_times_are_refused(anna):
    for seconds in (-1, 90_000):
        assert anna.post("/api/time", visit=str(uuid.uuid4()), seconds=seconds).status_code == 422


def long_pack():
    data = base_pack()
    data["words"] += [
        {"id": f"ord{n}", "lesson": 1, "text": f"ord{n}", "pos": "other", "meanings": [f"wort{n}"]}
        for n in range(20)
    ]
    data["grammar"] = []
    return data


@pytest.fixture
def quiet(settings, pack_path):
    write_pack(pack_path, long_pack())
    app = create_app(settings)
    app.state.now = lambda: NOW
    with TestClient(app) as client:
        yield Person(client, "anna")


def answer_all(person, session):
    for n, step in enumerate(session["steps"]):
        if exercise := step.get("exercise"):
            word = exercise["id"].split(":")[1]
            known = {"hus": ("Haus", "ett hus"), "jag": ("ich", "jag"), "köpa": ("kaufen", "köper")}
            read, write = known.get(word, (word.replace("ord", "wort"), word))
            person.answer(session, n, write if exercise["skill"] == "write" else read)


def finish_day(person):
    while (session := person.session())["steps"]:
        answer_all(person, session)


def intros(session):
    return [s["word"]["text"] for s in session["steps"] if s["type"] == "intro"]


def test_the_day_is_done_but_going_on_is_possible(quiet):
    assert quiet.get("/api/me").json()["done"] is False
    finish_day(quiet)
    me = quiet.get("/api/me").json()
    assert (me["done"], me["today"]["new_words"]) == (True, 5)
    met = set()
    for _ in range(3):
        more = quiet.session(extra=True)
        assert len(intros(more)) == 5
        assert not met & set(intros(more)), "always new ones"
        met |= set(intros(more))
        answer_all(quiet, more)
    assert quiet.get("/api/me").json()["today"]["new_words"] == 20


def test_going_on_practises_earlier_words_without_rescheduling(quiet):
    finish_day(quiet)
    app = quiet.client.app

    def states():
        with app.state.db.transaction() as conn:
            rows = conn.execute(
                "SELECT item_id, skill, due FROM item_state ORDER BY item_id, skill"
            ).fetchall()
        return {(r["item_id"], r["skill"]): r["due"] for r in rows}

    before = states()
    more = quiet.session(extra=True)
    old = [n for n, s in enumerate(more["steps"]) if s["type"] == "exercise" and not s["new"]]
    assert len(old) == 5
    for step in old:
        assert quiet.answer(more, step, "falsch", give_up=True).json()["final"]
    after = states()
    assert {k: after[k] for k in before} == before


def test_progress_shows_what_was_done(quiet):
    finish_day(quiet)
    quiet.post("/api/time", visit=str(uuid.uuid4()), seconds=90)
    progress = quiet.get("/api/progress").json()
    assert progress["today"] == {"seconds": 90, "answers": 10, "solved": 10, "new_words": 5}
    assert (progress["days"], progress["lesson"]) == (1, {"number": 1, "met": 5, "size": 23})


# --- settings ----------------------------------------------------------------------------------


def make(**extra):
    return Settings(_env_file=None, database_url="x", proxy_secret="x" * 16, **extra)


def test_speech_needs_key_and_region():
    assert make(speech_key="k", speech_region="germanywestcentral").speech_enabled
    assert not make(speech_key="k").speech_enabled
    assert not make(speech_key="", speech_region="").speech_enabled, "an empty setting means: none"


@pytest.mark.parametrize("region", ["evil.example/", "a b", "x@y", "ä"])
def test_the_region_cannot_lead_the_key_astray(region):
    with pytest.raises(ValueError, match="letters and digits"):
        make(speech_key="k", speech_region=region)


def test_strangers_are_refused_before_anything_is_read(http, ear):
    reply = http.post("/api/speech/word/hus", content=tone(), headers=headers(secret="wrong-wrong-wrong"))
    assert reply.status_code == 401
    assert ear.references == []
