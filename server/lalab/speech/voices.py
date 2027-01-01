"""A synthetic voice for everything in the pack, asked for once and then kept."""

import hashlib
import logging
import threading
from collections.abc import Iterator
from typing import NamedTuple, Protocol

import psycopg
from psycopg_pool import PoolTimeout

from ..db import Connection, Database
from ..pack import LanguagePack
from .base import SpeechUnavailable

log = logging.getLogger("lalab.voices")
# The free tier allows 20 requests a minute. Learners need some of them too.
PAUSE = 4.0
LONGEST_PAUSE = 900.0
VERSION = "1"  # a new number means: ask for everything again


class Voice(Protocol):
    def say(self, text: str, locale: str, voice: str, *, slow: bool = False) -> bytes: ...


class Take(NamedTuple):
    """One recording of one item."""

    kind: str
    item_id: str
    voice: int = 0
    slow: bool = False


class VoiceLibrary:
    def __init__(self, db: Database, pack: LanguagePack, voice: Voice | None, pause: float = PAUSE) -> None:
        self._db, self._pack, self._pause = db, pack, pause
        self._voice = voice if pack.meta.voices else None
        self._ready: set[str] = set()
        self._stop = threading.Event()
        self._thread: threading.Thread | None = None

    @property
    def enabled(self) -> bool:
        return self._voice is not None

    def start(self) -> None:
        """Collects what is missing in the background, in the order in which it is taught."""
        if self.enabled:
            self._thread = threading.Thread(target=self._collect, name="voices", daemon=True)
            self._thread.start()

    def stop(self) -> None:
        self._stop.set()
        if self._thread:
            self._thread.join(timeout=1)

    def is_ready(self, take: Take) -> bool:
        key = self._key(take)
        return self.enabled and key is not None and key in self._ready

    def get(self, take: Take, pack: LanguagePack | None = None) -> bytes | None:
        """The recording, asked for now if it is not there yet. None if there is no such item."""
        key, text = self._key(take, pack), (pack or self._pack).spoken_text(take.kind, take.item_id)
        if self._voice is None or key is None or text is None:
            return None
        with self._db.transaction() as conn:
            row = conn.execute("SELECT audio FROM voice_cache WHERE key = %s", (key,)).fetchone()
        if row:
            self._ready.add(key)
            return bytes(row["audio"])
        meta = self._pack.meta
        audio = self._voice.say(text, meta.locale, meta.voices[take.voice], slow=take.slow)
        with self._db.transaction() as conn:
            conn.execute(
                "INSERT INTO voice_cache (key, audio) VALUES (%s, %s) ON CONFLICT DO NOTHING", (key, audio)
            )
        self._ready.add(key)
        return audio

    def forget(self, conn: Connection, before: LanguagePack, after: LanguagePack) -> None:
        """Removes what was said with somebody's old answers. Others get theirs again when they need it."""
        now = after.personal_texts()
        takes = [
            Take(*item, voice, slow)
            for item, text in before.personal_texts().items()
            if now.get(item) != text
            for voice in range(len(self._pack.meta.voices))
            for slow in (False, True)
        ]
        keys = [key for take in takes if (key := self._key(take, before))]
        conn.execute("DELETE FROM voice_cache WHERE key = ANY(%s)", (keys,))
        self._ready -= set(keys)

    def _key(self, take: Take, pack: LanguagePack | None = None) -> str | None:
        text = (pack or self._pack).spoken_text(take.kind, take.item_id)
        if text is None or not 0 <= take.voice < len(self._pack.meta.voices):
            return None
        parts = (VERSION, self._pack.meta.voices[take.voice], "slow" if take.slow else "normal", text)
        return hashlib.sha256("\0".join(parts).encode()).hexdigest()

    def _takes(self) -> Iterator[Take]:
        words = list(self._pack.words)
        yield from (Take("word", w) for w in words)
        for voice in range(1, len(self._pack.meta.voices)):
            yield from (Take("word", w, voice) for w in words)
        yield from (Take("word", w, slow=True) for w in words)

    def _load(self) -> None:
        with self._db.transaction() as conn:
            self._ready |= {r["key"] for r in conn.execute("SELECT key FROM voice_cache")}

    def _collect(self) -> None:
        pause, loaded = self._pause, False
        while not self._stop.is_set():
            try:
                if not loaded:
                    self._load()
                    loaded = True
                missing = next((t for t in self._takes() if not self.is_ready(t)), None)
                if missing is None:
                    log.info("all voices are ready")
                    return
                self.get(missing)
                pause = self._pause
            except (SpeechUnavailable, psycopg.Error, PoolTimeout) as error:
                pause = min(LONGEST_PAUSE, pause * 2)
                log.warning("voices: %s, next try in %.0f s", error, pause)
            self._stop.wait(pause)
