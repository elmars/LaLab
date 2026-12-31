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
from lalab.speech.audio import AudioError, is_silent, seconds, to_wav16k
from lalab.speech.azure import AzureAssessor
from lalab.speech.base import Assessment, PhoneTarget, SpeechUnavailable, Thresholds, WordScore, judge
from lalab.speech.check import report, synthesise
from lalab.speech.quota import reserve
from lalab.speech.service import evaluate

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

SECOND_OF_THREE = PhoneTarget(word=0, phone=1, phones=3)


@pytest.mark.parametrize(
    ("score", "verdict"),
    [(0, "deviates"), (59.9, "deviates"), (60, "unsure"), (65, "unsure"), (65.1, "pass"), (100, "pass")],
)
def test_score_decides(score, verdict):
    assert judge(spoken([95, score, 95]), SECOND_OF_THREE, Thresholds()) == verdict


def test_only_the_practised_sound_counts():
    assert judge(spoken([10, 95, 95]), SECOND_OF_THREE, Thresholds()) == "pass"


@pytest.mark.parametrize("phones", [[95, 10], [95, 10, 95, 95], []])
def test_no_blame_if_the_sounds_cannot_be_matched(phones):
    assert judge(spoken(phones), SECOND_OF_THREE, Thresholds()) == "unsure"


def test_no_blame_without_a_score():
    assert judge(spoken([95, None, 95]), SECOND_OF_THREE, Thresholds()) == "unsure"


def test_no_blame_for_a_feature_that_is_switched_off():
    assert judge(spoken([95, 10, 95]), SECOND_OF_THREE, Thresholds(enabled=False)) == "unsure"


def test_nothing_heard():
    assert judge(Assessment(()), SECOND_OF_THREE, Thresholds()) == "no_speech"
    assert judge(spoken([0, 0, 0], 0, "Omission"), SECOND_OF_THREE, Thresholds()) == "no_speech"


def test_another_word_is_not_a_mispronounced_one():
    assert judge(spoken([20, 15, 30], accuracy=20), SECOND_OF_THREE, Thresholds()) == "not_recognised"


def test_one_bad_sound_in_a_short_word_is_still_that_word():
    assert judge(spoken([95, 5, 90], accuracy=55), SECOND_OF_THREE, Thresholds()) == "deviates"


@pytest.mark.parametrize(
    ("accuracy", "others", "verdict"),
    [(59.9, 59.9, "not_recognised"), (60, 59.9, "deviates"), (59.9, 60, "deviates")],
)
def test_where_a_mispronounced_word_becomes_another_word(accuracy, others, verdict):
    assert judge(spoken([others, 15, others], accuracy), SECOND_OF_THREE, Thresholds()) == verdict


def test_inserted_words_do_not_shift_the_target():
    words = (WordScore("eh", 0, "Insertion", (50.0,)), WordScore("hus", 90, "None", (95.0, 20.0, 95.0)))
    assert judge(Assessment(words), SECOND_OF_THREE, Thresholds()) == "deviates"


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
    azure.status, azure.location = 307, elsewhere.url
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
    return evaluate(speech, raw, "hus", "sv-SE", SECOND_OF_THREE, Thresholds(), budget)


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


def test_synthetic_voice_is_requested_safely(azure):
    azure.body = tone()
    assert synthesise(KEY, azure.url, "a < b & c", "sv-SE", "sv-SE-SofieNeural") == tone()
    path, headers, body = azure.requests[0]
    assert path == "/cognitiveservices/v1"
    assert headers["X-Microsoft-OutputFormat".title()] == "riff-16khz-16bit-mono-pcm"
    assert "a &lt; b &amp; c" in body.decode()


def test_report_shows_whether_the_sounds_can_be_matched():
    good = {"hus": spoken([95, 90, 92]), "sol": spoken([90, 91], text="sol")}
    lines, usable = report([("hus", 3), ("sol", 3)], lambda word, reference: good[word])
    assert usable == 1
    assert "hus" in lines[0] and "ok" in lines[0]
    assert "2 instead of 3" in lines[1]
