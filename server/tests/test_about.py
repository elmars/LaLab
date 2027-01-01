"""Personal questions: asked at the right time, kept apart from other people's, and gone when deleted."""

from datetime import timedelta

import pytest
from conftest import NOW
from fastapi.testclient import TestClient
from packs import base_pack, write_pack
from test_api import Person
from test_speaking import PERFECT, Ear, Mouth, tone

from lalab.app import create_app
from lalab.pack import load_pack, validate_pack
from lalab.personal import Value, fill, is_plain
from lalab.speech.base import Assessment, WordScore
from lalab.speech.voices import VoiceLibrary

ABOUT = [
    {
        "id": "name", "after": ["jag"], "label": "Dein Name", "question": "Vad heter du?",
        "translation": "Wie heißt du?", "frame": "Jag heter ___.", "frame_translation": "Ich heiße ___.",
        "default": "Anna", "declinable": False,
    },
    {
        "id": "person", "after": ["jag", "hus"], "label": "Jemand", "question": "Vem?", "translation": "Wer?",
        "frames": {"hon": "Hon heter ___.", "han": "Han heter ___."}, "frame_translation": "Sie heißt ___.",
        "default": "Erik", "default_pronoun": "han",
    },
    {
        "id": "home", "after": ["jag"], "label": "Ort", "question": "Var?", "translation": "Wo?",
        "frame": "Jag bor i ___.", "frame_translation": "Ich wohne in ___.", "default": "Uppsala",
    },
    {
        "id": "late", "after": ["never"], "label": "x", "question": "x", "translation": "x",
        "frame": "___", "frame_translation": "___", "default": "Xx",
    },
]  # fmt: skip


@pytest.fixture
def personal_data():
    data = base_pack()
    data["meta"] |= {"voices": ["one"], "feminine": "hon", "pronouns": {"hon": "sie", "han": "er"}}
    data["about"] = [dict(q) for q in ABOUT[:3]]
    data["sentences"] += [
        {"id": "p1", "lesson": 1, "text": "{name} köper ett hus.", "translation": "{name} kauft ein Haus.",
         "source": "author"},
        {"id": "p2", "lesson": 1, "text": "{person} köper ett hus, ett hus.",
         "translation": "{person:Er|Sie} kauft zwei Häuser, {person}.", "source": "author"},
    ]  # fmt: skip
    exercise = data["grammar"][0]["exercises"][0]
    exercise |= {
        "type": "translate", "prompt": "{person} kauft ein Haus.", "accept": ["{person} köper ett hus."],
        "errors": [{"answer": "{person} ett hus köper", "tag": next(iter(data["grammar"][0]["tags"]))}],
    }  # fmt: skip
    exercise.pop("choices", None)
    exercise.pop("sentence", None)
    return data


@pytest.fixture
def app(settings, pack_path, personal_data):
    write_pack(pack_path, personal_data)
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


class Learner(Person):
    def tell(self, key, **body):
        return self.client.put(f"/api/about/{key}", json=body, headers=self.headers)

    def learn_words(self):
        """Meets every word. Whatever is answered does not matter here."""
        session = self.session()
        for n, step in enumerate(session["steps"]):
            if "exercise" in step:
                self.answer(session, n, "", give_up=True)

    def questions(self, **how):
        return [s["question"]["key"] for s in self.session(**how)["steps"] if s["type"] == "about"]


@pytest.fixture
def anna(http):
    return Learner(http, "anna")


# --- values and templates ----------------------------------------------------------------------


@pytest.mark.parametrize("text", ["Ben", "Åsa", "Karl-Heinz", "O'Neill", "Bad Kleinen", "Élodie"])
def test_real_names_and_places(text):
    assert is_plain(text)


@pytest.mark.parametrize(
    "text",
    ["", " ", "Ben ", "a  b", "x" * 31, "B3n", "<b>", "{name}", "a|b", "a_b", "Ben.",
     "-Ben", "a\nb", "Ben\n", "a&b"],
)  # fmt: skip
def test_anything_else_is_refused(text):
    assert not is_plain(text)


def test_templates_follow_the_pronoun():
    text = ["{x} ist {x:ein Freund|eine Freundin}.", {"k": "{y}"}]
    assert fill(text, {"x": Value("Bo", "han")}, "hon") == ["Bo ist ein Freund.", {"k": "{y}"}]
    assert fill(text, {"x": Value("Bo", "hon")}, "hon")[0] == "Bo ist eine Freundin."
    assert fill(text, {"x": Value("Bo", "hen")}, "hon")[0] == "Bo ist ein Freund."


@pytest.mark.parametrize(("name", "owner"), [("Anna", "Annas"), ("Jonas", "Jonas"), ("Max", "Max")])
def test_what_belongs_to_somebody(name, owner):
    assert fill("{x}s hus, {x} sover", {"x": Value(name)}, "") == f"{owner} hus, {name} sover"


def test_defaults_are_used_until_somebody_answers(tmp_path, personal_data):
    pack = load_pack(write_pack(tmp_path, personal_data))
    assert validate_pack(pack) == []
    assert pack.sentences["p1"].text == "Anna köper ett hus."
    assert pack.sentences["p2"].translation == "Er kauft zwei Häuser, Erik."
    mine = pack.personal({"name": Value("Ben"), "person": Value("Eva Maria", "hon"), "nonsense": Value("x")})
    assert mine.sentences["p1"].text == "Ben köper ett hus."
    assert mine.sentences["p2"].translation == "Sie kauft zwei Häuser, Eva Maria."
    assert validate_pack(mine) == [], "names of several words have to be known as names"
    exercise = next(e for g in mine.grammar.values() for e in g.exercises if "Eva" in e.prompt)
    assert exercise.accept == ("Eva Maria köper ett hus.",)
    assert exercise.errors[0].answer == "Eva Maria ett hus köper"
    assert pack.sentences["p1"].text == "Anna köper ett hus.", "others keep theirs"
    assert pack.personal({}) is pack
    assert pack.personal({"name": Value("Ben")}) is pack.personal({"name": Value("Ben")})


def test_only_a_few_packs_are_kept(tmp_path, personal_data):
    pack = load_pack(write_pack(tmp_path, personal_data))
    for n in range(40):
        pack.personal({"name": Value("A" + chr(97 + n % 26) + chr(97 + n // 26))})
    assert len(pack._source._filled) == 32


@pytest.mark.parametrize(
    ("change", "code"),
    [
        ({"after": ["never"]}, "unknown_word: never"),
        ({"frame": "Jag heter."}, "frame_without_gap"),
        ({"default": "x1"}, "default_not_plain"),
        ({"frames": {"hen": "Hen ___."}, "default_pronoun": "hen"}, "pronoun_not_explained: hen"),
        ({"frames": {"hon": "Hon ___."}}, "default_without_pronoun"),
    ],
)
def test_mistakes_in_questions(tmp_path, personal_data, change, code):
    personal_data["about"][0] |= change
    assert [e.code for e in validate_pack(load_pack(write_pack(tmp_path, personal_data)))] == [code]


def test_a_template_without_a_question(tmp_path, personal_data):
    personal_data["sentences"][-1]["translation"] = "{nobody}"
    codes = [e.code for e in validate_pack(load_pack(write_pack(tmp_path, personal_data)))]
    assert codes == ["unknown_name: nobody"]


# --- being asked -------------------------------------------------------------------------------


def test_questions_come_once_their_words_are_known(anna):
    assert anna.questions() == []
    anna.learn_words()
    session = anna.session()
    assert [s["type"] for s in session["steps"][:3]] == ["about", "about", "rule"], "two at most"
    assert session["steps"][0]["question"] == {
        "key": "name", "label": "Dein Name", "question": "Vad heter du?", "translation": "Wie heißt du?",
        "hint": None, "frame": "Jag heter ___.", "frames": {}, "pronouns": {},
        "frame_translation": "Ich heiße ___.",
        "declinable": False,
    }  # fmt: skip
    assert anna.questions(minutes=7) == [], "a short review stays short"


def test_an_answer_appears_in_sentences_from_then_on(anna, http):
    anna.learn_words()
    reply = anna.tell("name", value="  Ben. ")
    assert reply.json() == {"steps": None, "sentence": "Jag heter Ben.", "audio": "voice/about/name?voice=0"}
    assert anna.questions() == ["person", "home"]
    assert anna.get("/api/me").json()["name"] == "Ben"
    texts = [s["text"] for s in anna.get("/api/practice").json()["sentences"]]
    assert "Ben köper ett hus." in texts
    assert anna.get("/api/voice/about/name").content == b"Jag heter Ben.|one|False"
    assert anna.get("/api/voice/sentence/p1").content == b"Ben k\xc3\xb6per ett hus.|one|False"
    clara = Learner(http, "clara")
    assert clara.get("/api/about").json() == []
    assert clara.get("/api/voice/about/name").status_code == 404
    assert clara.get("/api/voice/sentence/p1").content == b"Anna k\xc3\xb6per ett hus.|one|False"


def test_an_answer_changes_the_session_that_asked(anna, http):
    anna.learn_words()
    session = anna.session()
    before = [s["exercise"]["prompt"] for s in session["steps"] if "exercise" in s]
    assert "Erik kauft ein Haus." in before
    n = next(n for n, s in enumerate(session["steps"]) if "Erik" in s.get("exercise", {}).get("prompt", ""))
    reply = anna.tell("person", value="Eva", pronoun="hon", session_id=session["id"]).json()
    after = [s["exercise"]["prompt"] for s in reply["steps"] if "exercise" in s]
    assert after == [p.replace("Erik", "Eva") for p in before]
    assert anna.answer(session, n, "Eva köper ett hus.").json()["result"] == "correct"
    again = anna.tell("person", value="Ida", pronoun="hon", session_id=session["id"]).json()
    assert again["steps"][n]["exercise"]["prompt"] == "Eva kauft ein Haus.", "what was answered stays"
    assert Learner(http, "clara").tell("name", value="Bo", session_id=session["id"]).status_code == 404


def test_the_pronoun_decides_about_the_sentence(anna):
    assert anna.tell("person", value="Eva").status_code == 422
    assert anna.tell("person", value="Eva", pronoun="de").status_code == 422
    assert anna.tell("person", value="Eva", pronoun="hon").json()["sentence"] == "Hon heter Eva."
    known = anna.get("/api/about").json()
    assert [(k["key"], k["value"], k["pronoun"], k["sentence"]) for k in known] == [
        ("person", "Eva", "hon", "Hon heter Eva.")
    ]


def test_not_now_and_nothing_to_say(app, anna):
    anna.learn_words()
    assert anna.tell("name").status_code == 422, "everybody has a name"
    assert anna.tell("name", later=True).json() == {"steps": None, "sentence": None, "audio": None}
    assert anna.tell("person").status_code == 200
    assert anna.questions() == ["home"]
    app.state.now = lambda: NOW + timedelta(days=3, minutes=1)
    assert anna.questions() == ["name", "home"], "only what was put off comes back"
    assert anna.get("/api/about").json() == []


@pytest.mark.parametrize("value", ["", "<script>", "x" * 31, "x" * 99, "{home}", "Ben & Co", "1"])
def test_strange_answers_are_refused(anna, value):
    assert anna.tell("name", value=value).status_code == 422
    assert anna.get("/api/about").json() == []


def test_unknown_questions(anna):
    assert anna.tell("nope", value="Ben").status_code == 404
    assert anna.client.delete("/api/about/name", headers=anna.headers).status_code == 404


def test_forgetting_removes_the_recordings_too(app, anna, http):
    anna.tell("name", value="Ben")
    anna.get("/api/voice/about/name?slow=true")
    anna.get("/api/voice/sentence/p1")
    anna.get("/api/voice/sentence/p2")

    def said():
        with app.state.db.transaction() as conn:
            rows = conn.execute("SELECT convert_from(audio, 'UTF8') AS a FROM voice_cache").fetchall()
        return {r["a"].split("|")[0] for r in rows}

    assert {"Jag heter Ben.", "Ben köper ett hus.", "Erik köper ett hus, ett hus."} <= said()
    assert (
        Learner(http, "clara")
        .client.delete("/api/about/name", headers=Learner(http, "clara").headers)
        .status_code
        == 404
    )
    assert anna.client.delete("/api/about/name", headers=anna.headers).status_code == 204
    assert not any("Ben" in text for text in said())
    assert "Erik köper ett hus, ett hus." in said()
    assert anna.get("/api/me").json()["name"] == "anna"


def test_changing_an_answer_removes_the_old_recordings(app, anna):
    anna.tell("name", value="Ben")
    anna.get("/api/voice/about/name")
    anna.tell("name", value="Bo")
    with app.state.db.transaction() as conn:
        rows = conn.execute("SELECT 1 FROM voice_cache WHERE audio LIKE %s", (b"%Ben%",)).fetchall()
    assert rows == []
    assert anna.get("/api/voice/about/name").content.startswith(b"Jag heter Bo.")


def test_the_own_sentence_can_be_said(app, anna):
    words = tuple(WordScore(w, 90, "None", ()) for w in ("jag", "heter", "ben"))
    app.state.assessor.script = [Assessment(words)]
    anna.tell("name", value="Ben")
    reply = anna.client.post("/api/speech/about/name", content=tone(), headers=anna.headers)
    assert reply.json()["verdict"] == "pass"
    assert app.state.assessor.references == [("Jag heter Ben.", "sv-SE")]


# --- voices that stay at home ------------------------------------------------------------------


@pytest.mark.parametrize(
    ("groups", "allowed"),
    [("users", True), ("", True), ("users|lalab-ohne-aufnahme", False), ("lalab-ohne-aufnahme|x", False),
     ("lalab-ohne-aufnahme-x", True)],
)  # fmt: skip
def test_some_people_are_never_recorded(app, anna, groups, allowed):
    anna.headers["X-authentik-groups"] = groups
    app.state.assessor.script = [PERFECT]
    me = anna.get("/api/me").json()
    assert (me["speaking"], me["listening"]) == (allowed, True)
    reply = anna.client.post("/api/speech/word/hus", content=tone(), headers=anna.headers)
    assert reply.status_code == (200 if allowed else 403)
    assert len(app.state.assessor.references) == allowed
    assert anna.get("/api/voice/word/hus").status_code == 200
