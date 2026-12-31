"""Runs the app with a tiny made-up pack and an empty database, for tests in a real browser.

uv run python tests/demo.py 18090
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

from lalab.app import create_app
from lalab.clock import Clock
from lalab.config import Settings
from lalab.db import Database
from lalab.exercises import ItemKey
from lalab.scheduling import Memory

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
    {"type": "translate", "prompt": "Ich kaufe nicht.", "accept": ["Jag köper inte."]},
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


def demo_pack(root: Path) -> Path:
    path = write_pack(root / "pack", {
        "meta": {"id": "sv", "name": "Schwedisch", "locale": "sv-SE", "base_language": "de",
                 "distinct_letters": "åäö"},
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


def knows_all_words(db: Database, clock: Clock, name: str) -> None:
    """Somebody who learnt the words yesterday and is ready for the first rule."""
    yesterday = datetime.now(UTC) - timedelta(days=1)
    with db.transaction() as conn:
        user = conn.execute("INSERT INTO users (username) VALUES (%s) RETURNING id", (name,)).fetchone()["id"]
        memory = Memory(conn, user, "sv", clock)
        for word, *_ in WORDS:
            for skill in ("hear", "read"):
                item = ItemKey("word", word, skill)
                memory.introduce(item, yesterday)
                memory.record_answer(item, "correct", uuid.uuid4(), yesterday, f"word:{word}:{skill}")


def main(port: int) -> None:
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
                knows_all_words(db, Clock(settings.timezone, settings.day_start_hour), "ben")
            uvicorn.run(create_app(settings), host="127.0.0.1", port=port, log_level="warning")
        finally:
            admin.execute(f'DROP SCHEMA "{schema}" CASCADE')


if __name__ == "__main__":
    main(int(sys.argv[1]))
