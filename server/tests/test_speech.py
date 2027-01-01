"""Speech scoring against a stand-in for the service that can also misbehave."""

import base64
import contextlib
import io
import json
import math
import struct
import subprocess
import threading
import time
import wave
from datetime import UTC, datetime, timedelta
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

import pytest

from lalab.db import Database
from lalab.pack import LanguagePack, PackMeta, Sentence, Word, parse_sounds
from lalab.speech.audio import AudioError, is_silent, seconds, to_wav16k
from lalab.speech.azure import AzureAssessor, AzureVoice
from lalab.speech.base import Assessment, SpeechUnavailable, WordScore, expected_words, judge
from lalab.speech.check import WAV, report
from lalab.speech.quota import reserve
from lalab.speech.service import evaluate
from lalab.speech.voices import Take, VoiceLibrary

KEY = "test-speech-key"


def tone(duration=1.0, volume=0.3, rate=16000):
    buffer = io.BytesIO()
    with wave.open(buffer, "wb") as out:
        out.setnchannels(1)
        out.setsampwidth(2)
        out.setframerate(rate)
        count = int(duration * rate)
        samples = (int(volume * 32767 * math.sin(n / rate * 300 * math.tau)) for n in range(count))
        out.writeframes(b"".join(struct.pack("<h", s) for s in samples))
    return buffer.getvalue()


def spoken(phones, accuracy=90.0, error="None", text="hus"):
    return Assessment((WordScore(text, accuracy, error, tuple(phones)),))


# --- judgement ---------------------------------------------------------------------------------

HUS = expected_words("ett hus", "ett", parse_sounds("h u=long_u s=s"))


def said(*words):
    """Scores as (text, accuracy, sounds[, error])."""
    return Assessment(tuple(WordScore(t, a, e[0] if e else "None", tuple(p)) for t, a, p, *e in words))


ETT = ("ett", 95, [95, 95])


def verdict_on(*sounds, accuracy=90, off=frozenset()):
    return judge(said(ETT, ("hus", accuracy, sounds)), HUS, off)


@pytest.mark.parametrize(
    ("score", "mark", "verdict"),
    [
        (0, "weak", "deviates"),
        (59.9, "weak", "deviates"),
        (60, "unclear", "pass"),
        (65, "unclear", "pass"),
        (65.1, "good", "pass"),
        (None, "unclear", "pass"),
    ],
)
def test_each_sound_is_marked(score, mark, verdict):
    feedback = verdict_on(95, score, 95)
    assert feedback.verdict == verdict
    marks = [(s.letters, s.mark) for s in feedback.words[1].sounds]
    assert marks == [("h", "good"), ("u", mark), ("s", "good")]


def test_only_the_weakest_sound_is_worked_on():
    weakness = verdict_on(95, 50, 30).weakness
    assert (weakness.letters, weakness.feature, weakness.word) == ("s", "s", "hus")


def test_a_disputed_feature_is_no_longer_judged():
    assert verdict_on(95, 10, 95, off={"long_u"}).verdict == "pass"
    assert verdict_on(95, 10, 95, off={"s"}).verdict == "deviates"


def test_the_way_of_saying_it_that_fits_is_used():
    expected = expected_words("jag", None, parse_sounds(["j ag", "j a g"]))
    assert [s.letters for s in judge(said(("jag", 90, [90, 90])), expected).words[0].sounds] == ["j", "ag"]
    assert len(judge(said(("jag", 90, [90, 90, 90])), expected).words[0].sounds) == 3


@pytest.mark.parametrize("sounds", [[95, 10], [95, 10, 95, 95], []])
def test_without_matching_sounds_only_the_word_is_judged(sounds):
    good = judge(said(ETT, ("hus", 80, sounds)), HUS)
    assert (good.verdict, [s.letters for s in good.words[1].sounds]) == ("pass", ["hus"])
    assert judge(said(ETT, ("hus", 63, sounds)), HUS).verdict == "unsure"


def test_nothing_heard():
    assert judge(Assessment(()), HUS).verdict == "no_speech"
    assert judge(said(("ett", 0, [], "Omission"), ("hus", 0, [], "Omission")), HUS).verdict == "no_speech"


def test_another_word_is_not_a_mispronounced_one():
    assert verdict_on(20, 15, 30, accuracy=20).verdict == "not_recognised"
    other = said(("ett", 0, [], "Omission"), ("hus", 0, [], "Omission"), ("bok", 0, [50], "Insertion"))
    assert judge(other, HUS).verdict == "not_recognised"


@pytest.mark.parametrize(
    ("accuracy", "others", "verdict"),
    [(59.9, 59.9, "not_recognised"), (60, 59.9, "deviates"), (59.9, 60, "deviates")],
)
def test_where_a_mispronounced_word_becomes_another_word(accuracy, others, verdict):
    assert verdict_on(others, 15, others, accuracy=accuracy).verdict == verdict


def test_the_right_article_does_not_save_the_wrong_word():
    assert judge(said(ETT, ("hus", 0, [], "Omission")), HUS).verdict == "not_recognised"


def test_a_missing_article_is_named():
    feedback = judge(said(("ett", 0, [], "Omission"), ("hus", 95, [95, 95, 95])), HUS)
    assert feedback.verdict == "deviates"
    assert (feedback.weakness.word, feedback.weakness.missing) == ("ett", True)


def test_inserted_and_dropped_words_do_not_shift_the_others():
    eh = ("eh", 0, [50], "Insertion")
    assert judge(said(eh, ETT, eh, ("hus", 90, [95, 20, 95])), HUS).weakness.letters == "u"
    dropped = judge(said(("hus", 90, [95, 95, 95])), HUS)
    assert dropped.weakness.word == "ett"
    assert [s.mark for s in dropped.words[1].sounds] == ["good"] * 3


def test_a_sentence_counts_as_recognised_if_half_of_it_was():
    sentence = expected_words("Jag köper inte huset.")
    assert [e.text for e in sentence] == ["Jag", "köper", "inte", "huset"]
    good, bad = [("jag", 90, []), ("köper", 90, [])], [("inte", 10, []), ("huset", 10, [])]
    assert judge(said(*good, *bad), sentence).verdict == "deviates"
    assert judge(said(good[0], ("köper", 10, []), *bad), sentence).verdict == "not_recognised"


# --- recordings --------------------------------------------------------------------------------


def encode(*arguments):
    command = ["ffmpeg", "-v", "error", "-f", "wav", "-i", "pipe:0", *arguments, "pipe:1"]
    return subprocess.run(command, input=tone(rate=48000), capture_output=True, check=True).stdout


@pytest.mark.parametrize(
    "arguments",
    [
        # What Safari and Chrome record.
        ["-c:a", "aac", "-movflags", "frag_keyframe+empty_moov", "-f", "mp4"],
        ["-c:a", "libopus", "-f", "webm"],
    ],
)
def test_recordings_of_both_browsers_are_converted(arguments):
    converted = to_wav16k(encode(*arguments))
    with wave.open(io.BytesIO(converted)) as reader:
        assert (reader.getframerate(), reader.getnchannels(), reader.getsampwidth()) == (16000, 1, 2)
    assert seconds(converted) == pytest.approx(1.0, abs=0.1)
    assert not is_silent(converted)


@pytest.mark.parametrize(
    "raw",
    [
        b"",
        b"not a recording",
        b"#EXTM3U\n#EXTINF:1,\nfile:///etc/passwd\n",  # a playlist must never open other files
        b"ffconcat version 1.0\nfile '/etc/passwd'\n",
        b"x" * 5_000_000,
    ],
)
def test_anything_else_is_refused(raw):
    with pytest.raises(AudioError):
        to_wav16k(raw)


def test_long_recordings_are_cut():
    assert seconds(to_wav16k(tone(40))) <= 15


def test_silence_is_noticed():
    assert is_silent(tone(volume=0))
    assert is_silent(tone(volume=0.001))
    assert not is_silent(tone(volume=0.05))


# --- the service -------------------------------------------------------------------------------


class Service:
    def __init__(self):
        self.status, self.body, self.delay, self.location, self.requests = 200, {}, 0.0, None, []
        service = self

        class Handler(BaseHTTPRequestHandler):
            def do_POST(self):
                body = self.rfile.read(int(self.headers["content-length"]))
                service.requests.append((self.path, dict(self.headers), body))
                time.sleep(service.delay)
                payload = (
                    service.body if isinstance(service.body, bytes) else json.dumps(service.body).encode()
                )
                self.send_response(service.status)
                if service.location:
                    self.send_header("Location", service.location)
                self.send_header("Content-Length", str(len(payload)))
                self.end_headers()
                with contextlib.suppress(BrokenPipeError):
                    self.wfile.write(payload)

            def do_GET(self):
                service.requests.append((self.path, dict(self.headers), b""))
                self.send_response(200)
                self.end_headers()

            def log_message(self, *_):
                pass

        self.server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        threading.Thread(target=self.server.serve_forever, daemon=True).start()
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def close(self):
        self.server.shutdown()
        self.server.server_close()


@pytest.fixture
def azure():
    service = Service()
    yield service
    service.close()


def reply(scores=(95, 20, 96), nested=False, **extra):
    def score(value, **more):
        inner = {"AccuracyScore": value, **more}
        return {"PronunciationAssessment": inner} if nested else inner

    word = {"Word": "hus", **score(70, ErrorType="None")}
    word["Phonemes"] = [{"Phoneme": "", **score(value)} for value in scores]
    return {"RecognitionStatus": "Success", "NBest": [{"Lexical": "hus", "Words": [word]}], **extra}


def assessor(azure, timeout=2.0):
    return AzureAssessor(KEY, azure.url, timeout)


@pytest.mark.parametrize("nested", [False, True])
def test_scores_are_read(azure, nested):
    azure.body = reply(nested=nested)
    result = assessor(azure).assess(tone(), "hus", "sv-SE")
    assert result == Assessment((WordScore("hus", 70, "None", (95, 20, 96)),))


def test_request_says_what_is_needed_and_nothing_else(azure):
    azure.body = reply()
    recording = tone()
    assessor(azure).assess(recording, "Går du hem?", "sv-SE")
    path, headers, body = azure.requests[0]
    assert path == "/speech/recognition/conversation/cognitiveservices/v1?language=sv-SE&format=detailed"
    assert body == recording
    assert headers["Ocp-Apim-Subscription-Key"] == KEY
    assert headers["Content-Type"] == "audio/wav; codecs=audio/pcm; samplerate=16000"
    assert json.loads(base64.b64decode(headers["Pronunciation-Assessment"])) == {
        "ReferenceText": "Går du hem?",
        "GradingSystem": "HundredMark",
        "Granularity": "Phoneme",
        "Dimension": "Comprehensive",
        "EnableMiscue": "True",
    }


@pytest.mark.parametrize("status", ["NoMatch", "InitialSilenceTimeout", "BabbleTimeout"])
def test_nothing_understood(azure, status):
    azure.body = {"RecognitionStatus": status}
    assert assessor(azure).assess(tone(), "hus", "sv-SE") == Assessment(())


@pytest.mark.parametrize(
    ("status", "body"),
    [
        (401, {}),
        (403, {}),
        (429, {}),
        (500, {}),
        (200, b"<html>"),
        (200, b"[]"),
        (200, {"RecognitionStatus": "Error"}),
        (200, {"RecognitionStatus": "Success", "NBest": []}),
        (200, {"RecognitionStatus": "Success", "NBest": [{"Words": [{"Word": "hus"}]}]}),
    ],
)
def test_every_failure_of_the_service_means_unavailable(azure, status, body):
    azure.status, azure.body = status, body
    with pytest.raises(SpeechUnavailable):
        assessor(azure).assess(tone(), "hus", "sv-SE")


def test_waits_no_longer_than_allowed(azure):
    azure.delay = 3
    started = time.monotonic()
    with pytest.raises(SpeechUnavailable):
        assessor(azure, timeout=0.3).assess(tone(), "hus", "sv-SE")
    assert time.monotonic() - started < 1


def test_the_key_never_follows_a_redirect(azure):
    elsewhere = Service()
    azure.status, azure.location = 302, elsewhere.url
    try:
        with pytest.raises(SpeechUnavailable):
            assessor(azure).assess(tone(), "hus", "sv-SE")
        assert elsewhere.requests == []
    finally:
        elsewhere.close()


def test_no_connection():
    with pytest.raises(SpeechUnavailable):
        AzureAssessor(KEY, "http://127.0.0.1:9", 1).assess(tone(), "hus", "sv-SE")


def test_the_key_is_not_shown_by_accident(azure):
    azure.status = 401
    with pytest.raises(SpeechUnavailable) as error:
        assessor(azure).assess(tone(), "hus", "sv-SE")
    assert KEY not in repr(assessor(azure)) + str(error.value) + repr(error.value.__cause__)


# --- monthly limit and the whole way -----------------------------------------------------------

JANUARY = datetime(2027, 1, 31, 12, tzinfo=UTC)


@pytest.fixture
def conn(database_url):
    with Database(database_url) as db:
        db.migrate()
        with db.transaction() as connection:
            yield connection


def test_monthly_limit(conn):
    assert reserve(conn, 60, 100, JANUARY)
    assert not reserve(conn, 41, 100, JANUARY)
    assert reserve(conn, 40, 100, JANUARY)
    assert not reserve(conn, 1, 100, JANUARY)
    assert reserve(conn, 1, 100, JANUARY + timedelta(days=1))


class Scripted:
    def __init__(self, result):
        self.result, self.calls = result, 0

    def assess(self, wav, reference, locale):
        self.calls += 1
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def run(conn, speech, raw=None, limit=1000):
    raw = tone() if raw is None else raw
    budget = partial(reserve, conn, limit=limit, now=JANUARY)
    expected = expected_words("hus", None, parse_sounds("h u s"))
    return evaluate(speech, raw, "hus", "sv-SE", expected, budget).verdict


def test_the_whole_way(conn):
    assert run(conn, Scripted(spoken([95, 20, 95]))) == "deviates"
    assert run(conn, Scripted(spoken([95, 90, 95]))) == "pass"


def test_silence_is_not_sent_and_costs_nothing(conn):
    speech = Scripted(spoken([95, 20, 95]))
    assert run(conn, speech, tone(volume=0)) == "no_speech"
    assert run(conn, speech, tone(duration=0.05)) == "no_speech"
    assert run(conn, speech, b"broken") == "no_speech"
    assert speech.calls == 0
    assert reserve(conn, 1000, 1000, JANUARY)


def test_used_up_limit_is_not_a_mistake_of_the_learner(conn):
    speech = Scripted(spoken([95, 20, 95]))
    assert run(conn, speech, limit=0) == "unavailable"
    assert speech.calls == 0


def test_a_failing_service_is_not_a_mistake_of_the_learner(conn):
    assert run(conn, Scripted(SpeechUnavailable("down"))) == "unavailable"


def test_a_server_without_ffmpeg_does_not_blame_the_learner(conn, monkeypatch):
    monkeypatch.setenv("PATH", "/nowhere")
    assert run(conn, Scripted(spoken([95, 20, 95]))) == "unavailable"


def test_works_without_any_service(conn):
    assert run(conn, None) == "unavailable"


# --- first contact with the real service -------------------------------------------------------


def voice(azure, **extra):
    return AzureVoice(KEY, azure.url, 2).say("a < b & c", "sv-SE", "sv-SE-SofieNeural", **extra)


def test_synthetic_voice_is_requested_safely(azure):
    azure.body = b"sound"
    assert voice(azure) == b"sound"
    path, headers, body = azure.requests[0]
    assert path == "/cognitiveservices/v1"
    assert headers["X-Microsoft-OutputFormat".title()] == "audio-24khz-48kbitrate-mono-mp3"
    assert "a &lt; b &amp; c" in body.decode() and "prosody" not in body.decode()
    voice(azure, slow=True, audio_format=WAV)
    _, headers, body = azure.requests[1]
    assert headers["X-Microsoft-OutputFormat".title()] == WAV
    assert "<prosody rate='-30%'>a &lt; b" in body.decode()


@pytest.mark.parametrize(("status", "body"), [(401, {}), (429, {}), (200, b"")])
def test_a_silent_voice_is_an_expected_failure(azure, status, body):
    azure.status, azure.body = status, body
    with pytest.raises(SpeechUnavailable) as error:
        voice(azure)
    assert KEY not in str(error.value)


def test_the_voice_never_sends_the_key_elsewhere(azure):
    elsewhere = Service()
    azure.status, azure.location = 302, elsewhere.url
    try:
        with pytest.raises(SpeechUnavailable):
            voice(azure)
        assert elsewhere.requests == []
    finally:
        elsewhere.close()


def test_report_shows_whether_the_sounds_can_be_matched():
    good = {"hus": spoken([95, 90, 92]), "sol": spoken([90, 91], text="sol")}
    lines, usable = report([("hus", 3), ("sol", 3)], lambda word, reference: good[word])
    assert usable == 1
    assert "hus" in lines[0] and "ok" in lines[0]
    assert "2 instead of 3" in lines[1]


# --- the library of voices ---------------------------------------------------------------------


class Singer:
    def __init__(self, failures=0):
        self.failures, self.asked = failures, []

    def say(self, text, locale, voice, *, slow=False):
        if self.failures:
            self.failures -= 1
            raise SpeechUnavailable("down")
        self.asked.append((text, voice, slow))
        return f"{text}/{voice}/{slow}".encode()


WORDS = [
    Word(id="hus", lesson=1, text="hus", pos="noun", article="ett", meanings=("Haus",)),
    Word(id="sos", lesson=1, text="Ring 112!", spoken="Ring ett ett två!", pos="other", meanings=("x",)),
]


@pytest.fixture
def library(database_url):
    meta = PackMeta(id="xx", name="T", locale="sv-SE", base_language="de", voices=("a", "b"))
    pack = LanguagePack(meta, WORDS, [Sentence(id="s1", lesson=1, text="Hej!", translation="H", source="ai")])
    with Database(database_url) as db:
        db.migrate()
        yield lambda singer: VoiceLibrary(db, pack, singer, pause=0.001)


def wait_until(condition):
    deadline = time.monotonic() + 5
    while not condition():
        assert time.monotonic() < deadline, "took too long"
        time.sleep(0.01)


def test_everything_is_asked_for_once_and_kept(library):
    singer = Singer()
    first = library(singer)
    assert first.get(Take("word", "hus")) == b"ett hus/a/False"
    assert first.get(Take("word", "hus")) == b"ett hus/a/False"
    assert library(singer).get(Take("word", "hus")) == b"ett hus/a/False"
    assert singer.asked == [("ett hus", "a", False)]


def test_says_what_is_meant_rather_than_what_is_written(library):
    assert library(Singer()).get(Take("word", "sos")) == b"Ring ett ett tv\xc3\xa5!/a/False"


@pytest.mark.parametrize("take", [Take("word", "nope"), Take("word", "hus", 2), Take("sentence", "hus")])
def test_nothing_outside_the_pack_is_ever_said(library, take):
    singer = Singer()
    assert library(singer).get(take) is None
    assert singer.asked == []


def test_background_collection_survives_failures(library):
    singer = Singer(failures=3)
    voices = library(singer)
    assert not voices.is_ready(Take("word", "hus"))
    voices.start()
    wait_until(lambda: len(singer.asked) == 6)
    voices.stop()
    assert {a[1:] for a in singer.asked} == {("a", False), ("b", False), ("a", True)}
    assert voices.is_ready(Take("word", "hus", 1))
    again = library(singer)
    again.start()
    wait_until(lambda: again.is_ready(Take("word", "sos", 1)))
    again.stop()
    assert len(singer.asked) == 6, "a restart must not ask for anything again"


def test_without_a_key_there_is_no_voice(library):
    voices = library(None)
    voices.start()
    assert voices.get(Take("word", "hus")) is None
    assert not voices.is_ready(Take("word", "hus"))
