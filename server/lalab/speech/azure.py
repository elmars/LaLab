"""Azure Speech, through its interfaces for short recordings and for synthetic voices.

https://learn.microsoft.com/azure/ai-services/speech-service/rest-speech-to-text-short
https://learn.microsoft.com/azure/ai-services/speech-service/rest-text-to-speech
"""

import base64
import json
import urllib.error
import urllib.request
from concurrent.futures import ThreadPoolExecutor
from concurrent.futures import TimeoutError as DeadlineExceeded
from typing import Any
from urllib.parse import urlencode
from xml.sax.saxutils import escape, quoteattr

from .base import Assessment, SpeechUnavailable, WordScore

PATH = "/speech/recognition/conversation/cognitiveservices/v1"
MAX_REPLY = 1024 * 1024
NOTHING_UNDERSTOOD = ("NoMatch", "InitialSilenceTimeout", "BabbleTimeout")


def region_url(region: str) -> str:
    return f"https://{region}.stt.speech.microsoft.com"


def voice_url(region: str) -> str:
    return f"https://{region}.tts.speech.microsoft.com"


class _NoRedirects(urllib.request.HTTPRedirectHandler):
    """A redirect would hand the key to another address."""

    def redirect_request(self, *_: Any) -> None:
        return None


class AzureAssessor:
    def __init__(self, key: str, url: str, timeout: float = 10) -> None:
        self._key, self._url, self._timeout = key, url.rstrip("/"), timeout
        self._opener = urllib.request.build_opener(_NoRedirects)
        # The free tier handles one recording at a time. A second person waits for a moment.
        self._pool = ThreadPoolExecutor(1, "speech")

    def assess(self, wav: bytes, reference: str, locale: str) -> Assessment:
        # The timeout of a connection starts again with every byte. This one does not.
        try:
            return self._pool.submit(self._request, wav, reference, locale).result(self._timeout)
        except DeadlineExceeded:
            raise SpeechUnavailable("no answer in time") from None

    def _request(self, wav: bytes, reference: str, locale: str) -> Assessment:
        settings = {
            "ReferenceText": reference,
            "GradingSystem": "HundredMark",
            "Granularity": "Phoneme",
            "Dimension": "Comprehensive",
            "EnableMiscue": "True",
        }
        request = urllib.request.Request(  # noqa: S310 - the address comes from our own settings
            f"{self._url}{PATH}?{urlencode({'language': locale, 'format': 'detailed'})}",
            data=wav,
            headers={
                "Ocp-Apim-Subscription-Key": self._key,
                "Content-Type": "audio/wav; codecs=audio/pcm; samplerate=16000",
                "Accept": "application/json",
                "Pronunciation-Assessment": base64.b64encode(json.dumps(settings).encode()).decode(),
            },
        )
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                return _parse(json.loads(response.read(MAX_REPLY)))
        except urllib.error.HTTPError as error:
            raise SpeechUnavailable(f"status {error.code}") from None
        except (OSError, ValueError, KeyError, TypeError, AttributeError) as error:
            raise SpeechUnavailable(type(error).__name__) from None


MP3 = "audio-24khz-48kbitrate-mono-mp3"
MAX_AUDIO = 4 * 1024 * 1024


class AzureVoice:
    def __init__(self, key: str, url: str, timeout: float = 15) -> None:
        self._key, self._url, self._timeout = key, url.rstrip("/"), timeout
        self._opener = urllib.request.build_opener(_NoRedirects)

    def say(
        self, text: str, locale: str, voice: str, *, slow: bool = False, audio_format: str = MP3
    ) -> bytes:
        words = f"<prosody rate='-30%'>{escape(text)}</prosody>" if slow else escape(text)
        ssml = (
            f"<speak version='1.0' xmlns='http://www.w3.org/2001/10/synthesis' xml:lang={quoteattr(locale)}>"
            f"<voice name={quoteattr(voice)}>{words}</voice></speak>"
        )
        request = urllib.request.Request(  # noqa: S310 - the address comes from our own settings
            f"{self._url}/cognitiveservices/v1",
            data=ssml.encode(),
            headers={
                "Ocp-Apim-Subscription-Key": self._key,
                "Content-Type": "application/ssml+xml",
                "X-Microsoft-OutputFormat": audio_format,
                "User-Agent": "lalab",
            },
        )
        try:
            with self._opener.open(request, timeout=self._timeout) as response:
                audio = response.read(MAX_AUDIO)
        except urllib.error.HTTPError as error:
            raise SpeechUnavailable(f"status {error.code}") from None
        except (OSError, ValueError) as error:
            raise SpeechUnavailable(type(error).__name__) from None
        if not audio:
            raise SpeechUnavailable("empty recording")
        return audio


def _parse(reply: dict[str, Any]) -> Assessment:
    if reply["RecognitionStatus"] in NOTHING_UNDERSTOOD:
        return Assessment(())
    if reply["RecognitionStatus"] != "Success" or not reply["NBest"]:
        raise ValueError("no result")
    return Assessment(tuple(_word(w) for w in reply["NBest"][0]["Words"]))


def _word(word: dict[str, Any]) -> WordScore:
    scores = _scores(word)
    phones = tuple(_scores(p).get("AccuracyScore") for p in word.get("Phonemes", ()))
    return WordScore(word["Word"], scores["AccuracyScore"], scores.get("ErrorType", "None"), phones)


def _scores(entry: dict[str, Any]) -> dict[str, Any]:
    # Documented flat for this interface, but nested everywhere else.
    return entry.get("PronunciationAssessment", entry)
