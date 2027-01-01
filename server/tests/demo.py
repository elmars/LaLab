"""Runs the app with a tiny made-up pack and an empty database, for tests in a real browser.

uv run python tests/demo.py 18090
uv run python tests/demo.py 18091 speaking    (with a stand-in for the speech service)
"""

import io
import math
import struct
import sys
import tempfile
import uuid
import wave
from datetime import UTC, datetime, timedelta
from pathlib import Path

import psycopg
import uvicorn
from conftest import DATABASE_URL, PROXY_SECRET
from packs import write_pack

from lalab.about import remember
from lalab.app import create_app
from lalab.clock import Clock
from lalab.config import Settings
from lalab.db import Database
from lalab.exercises import ItemKey
from lalab.scheduling import Memory
from lalab.speech.base import Assessment, SpeechUnavailable, WordScore
from lalab.speech.voices import VoiceLibrary

SOUND = {"file": "ton.wav", "source": "test", "licence": "CC0", "synthetic": True}
WORDS = [
    ("jag", "other", None, "ich", []),
    ("köpa", "verb", None, "kaufen", ["köper"]),
    ("hus", "noun", "ett", "Haus", ["huset"]),
    ("inte", "other", None, "nicht", []),
    ("stor", "adjective", None, "groß", ["stort"]),
]
SENTENCES = [
    ("Jag köper huset.", "Ich kaufe das Haus."),
    ("Huset är inte stort.", "Das Haus ist nicht groß."),
]
EXERCISES = [
    {"type": "choice", "prompt": "Jag köper ___ huset.", "sentence": "Jag köper inte huset.",
     "accept": ["inte"], "choices": ["inte", "stort"]},
    {"type": "gap", "prompt": "Jag ___ inte huset.", "sentence": "Jag köper inte huset.",
     "accept": ["köper"]},
    {"type": "order", "prompt": "Ich kaufe das Haus nicht.", "accept": ["Jag köper inte huset."],
     "errors": [{"answer": "Jag köper huset inte", "tag": "place"}]},
    {"type": "translate", "prompt": "{person} kauft nicht.", "accept": ["{person} köper inte."]},
]  # fmt: skip


def tone() -> bytes:
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(8000)
        samples = (int(9000 * math.sin(n / 8000 * 440 * math.tau)) for n in range(3200))
        out.writeframes(b"".join(struct.pack("<h", s) for s in samples))
    return buffer.getvalue()


class Ear:
    """Finds the u in "hus" too weak every other time, never understands "inte", and fails for "stor"."""

    def __init__(self) -> None:
        self.houses = 0

    def assess(self, wav: bytes, reference: str, locale: str) -> Assessment:
        if reference == "stor":
            raise SpeechUnavailable("down")
        accuracy = 10 if reference == "inte" else 92
        sounds = (95.0, 30.0, 96.0) if reference == "ett hus" and self.houses % 2 == 0 else (95.0, 91.0, 96.0)
        self.houses += reference == "ett hus"
        words = [w.strip(".") for w in reference.lower().split()]
        return Assessment(
            tuple(WordScore(w, accuracy, "None", sounds if w == "hus" else (accuracy,) * 2) for w in words)
        )


class Mouth:
    def say(self, text: str, locale: str, voice: str, *, slow: bool = False) -> bytes:
        return tone()


def demo_pack(root: Path) -> Path:
    path = write_pack(root / "pack", {
        "meta": {"id": "sv", "name": "Schwedisch", "locale": "sv-SE", "base_language": "de",
                 "distinct_letters": "åäö", "voices": ["one", "two"],
                 "feminine": "hon", "levels": {"A1": 20}, "pronouns": {"hon": "sie", "han": "er"}},
        "about": [
            {"id": "name", "after": ["jag", "hus"], "label": "Dein Name", "question": "Vad heter du?",
             "translation": "Wie heißt du?", "frame": "Jag heter ___.",
             "frame_translation": "Ich heiße ___.", "default": "Anna", "declinable": False},
            {"id": "person", "after": ["inte", "stor"], "label": "Ein Mensch, der dir wichtig ist",
             "question": "Vem är viktig för dig?", "translation": "Wer ist dir wichtig?",
             "hint": "Diese Person kommt künftig in deinen Sätzen vor.",
             "frames": {"hon": "Hon heter ___.", "han": "Han heter ___."},
             "frame_translation": "Sie oder er heißt ___.", "default": "Erik", "default_pronoun": "han"},
        ],
        "sounds": {
            "features": {"long_u": {"title": "Das schwedische u", "tip": "Schieb die Lippen eng nach vorn."}},
            "words": {"jag": "j a g", "köpa": "k ö p a", "hus": "h u=long_u s", "inte": "i n t e",
                      "stor": "s t o r"},
        },
        "words": [
            {"id": i, "lesson": 1, "text": i, "pos": pos, "article": article, "meanings": [meaning],
             "forms": forms, "audio": SOUND}
            for i, pos, article, meaning, forms in WORDS
        ],
        "sentences": [
            {"id": f"s{n}", "lesson": 1, "text": text, "translation": translation, "source": "author"}
            for n, (text, translation) in enumerate(SENTENCES)
        ],
        "grammar": [{
            "id": "g01", "lesson": 1, "title": "Wo „inte“ steht",
            "rule": "„inte“ steht direkt nach dem gebeugten Verb.",
            "contrast": "Im Deutschen steht „nicht“ oft erst am Ende.",
            "examples": [{"text": "Jag köper inte huset.", "translation": "Ich kaufe das Haus nicht."}],
            "tags": {"place": "„inte“ steht vor dem Objekt."},
            "exercises": [{"id": f"g01-{n:02}", **e} for n, e in enumerate(EXERCISES, 1)],
        }],
    })  # fmt: skip
    (path / "audio").mkdir()
    (path / "audio" / SOUND["file"]).write_bytes(tone())
    return path


ALL_WORDS = [w for w, *_ in WORDS]
# Ben and Bea are ready for the first rule. The others learn together.
PEOPLE = {
    "ben": ALL_WORDS, "bea": ALL_WORDS, "frida": ALL_WORDS,
    "greta": ALL_WORDS, "hugo": ALL_WORDS,
    "ines": ["hus"], "jonas": ["hus"],
    "kira": ALL_WORDS, "leo": ALL_WORDS,
    "maja": ALL_WORDS, "nils.with.a.long.name@mail.example.org": ALL_WORDS,
    "otto": ALL_WORDS, "pia": ALL_WORDS,
    "rolf": ALL_WORDS, "sanna": ALL_WORDS, "tilda": ALL_WORDS,
    "uwe": ALL_WORDS, "vera": ALL_WORDS,
    "wilma": ["hus"], "xaver": ["hus"],
}  # fmt: skip


def knows(db: Database, clock: Clock, name: str, words: list[str], *, asked: bool) -> None:
    """Somebody who learnt these words yesterday.

    Without `asked`, the questions about the learner are still to come.
    """
    yesterday = datetime.now(UTC) - timedelta(days=1)
    with db.transaction() as conn:
        user = conn.execute("INSERT INTO users (username) VALUES (%s) RETURNING id", (name,)).fetchone()["id"]
        for question in ("name", "person") if asked else ():
            remember(conn, user, "sv", question, None, yesterday)
        memory = Memory(conn, user, "sv", clock)
        for word in words:
            for skill in ("hear", "read"):
                item = ItemKey("word", word, skill)
                memory.introduce(item, yesterday)
                memory.record_answer(item, "correct", uuid.uuid4(), yesterday, f"word:{word}:{skill}")


def main(port: int, *, speaking: bool = False) -> None:
    schema = f"demo_{uuid.uuid4().hex}"
    with (
        tempfile.TemporaryDirectory() as folder,
        psycopg.connect(DATABASE_URL, autocommit=True) as admin,
    ):
        admin.execute(f'CREATE SCHEMA "{schema}"')
        try:
            url = f"{DATABASE_URL}?options=-csearch_path%3D{schema}"
            settings = Settings(
                _env_file=None,
                database_url=url,
                proxy_secret=PROXY_SECRET,
                pack_path=demo_pack(Path(folder)),
                web_path=Path(__file__).parents[2] / "web" / "dist",
            )
            with Database(url) as db:
                db.migrate()
                clock = Clock(settings.timezone, settings.day_start_hour)
                for name, words in PEOPLE.items():
                    knows(db, clock, name, words, asked=name != "frida")
            app = create_app(settings)
            if speaking:
                app.state.assessor = Ear()
                app.state.voices = VoiceLibrary(app.state.db, app.state.pack, Mouth(), pause=0.01)
            uvicorn.run(app, host="127.0.0.1", port=port, log_level="warning")
        finally:
            admin.execute(f'DROP SCHEMA "{schema}" CASCADE')


if __name__ == "__main__":
    main(int(sys.argv[1]), speaking="speaking" in sys.argv)
