"""Finds out whether the speech service can do what LaLab needs, without recording anybody.

LALAB_SPEECH_KEY=... LALAB_SPEECH_REGION=germanywestcentral python -m lalab.speech.check

A synthetic voice says a few Swedish words, and the service scores them. That answers three questions:
does the pricing tier allow it, does the region support the language, and does the service split words into
the same sounds as the pack. It uses less than a minute of the monthly allowance.
"""

import os
import sys
import urllib.error
import urllib.request
from collections.abc import Callable, Sequence
from xml.sax.saxutils import escape, quoteattr

from .azure import AzureAssessor, region_url
from .base import Assessment, SpeechUnavailable

LOCALE, VOICE = "sv-SE", "sv-SE-SofieNeural"
# Words with the number of sounds that the dictionary gives them.
WORDS = [("hus", 3), ("sol", 3), ("bok", 3), ("hund", 4), ("köpa", 4), ("sju", 2), ("tjugo", 4), ("bord", 3)]


def synthesise(key: str, url: str, text: str, locale: str, voice: str) -> bytes:
    ssml = (
        f"<speak version='1.0' xml:lang={quoteattr(locale)}><voice name={quoteattr(voice)}>"
        f"{escape(text)}</voice></speak>"
    )
    request = urllib.request.Request(  # noqa: S310 - the address comes from our own settings
        f"{url}/cognitiveservices/v1",
        data=ssml.encode(),
        headers={
            "Ocp-Apim-Subscription-Key": key,
            "Content-Type": "application/ssml+xml",
            "X-Microsoft-OutputFormat": "riff-16khz-16bit-mono-pcm",
            "User-Agent": "lalab",
        },
    )
    with urllib.request.urlopen(request, timeout=15) as response:  # noqa: S310
        return response.read()


def report(
    words: Sequence[tuple[str, int]], assess: Callable[[str, str], Assessment]
) -> tuple[list[str], int]:
    lines, usable = [], 0
    for word, phones in words:
        result = assess(word, word)
        if not result.words:
            lines.append(f"{word:8} nothing understood")
            continue
        scores = result.words[0].phone_scores
        fits = len(scores) == phones
        usable += fits
        shown = " ".join("-" if s is None else f"{s:.0f}" for s in scores)
        note = "ok" if fits else f"{len(scores)} instead of {phones} sounds"
        lines.append(f"{word:8} word {result.words[0].accuracy:3.0f}   sounds {shown:20} {note}")
    return lines, usable


def main() -> int:
    key, region = os.environ.get("LALAB_SPEECH_KEY"), os.environ.get("LALAB_SPEECH_REGION")
    if not key or not region:
        print("Set LALAB_SPEECH_KEY and LALAB_SPEECH_REGION first.", file=sys.stderr)
        return 2
    assessor = AzureAssessor(key, region_url(region))
    voice_url = f"https://{region}.tts.speech.microsoft.com"

    def assess(word: str, reference: str) -> Assessment:
        return assessor.assess(synthesise(key, voice_url, word, LOCALE, VOICE), reference, LOCALE)

    try:
        lines, usable = report(WORDS, assess)
        print("\n".join(lines))
        mistaken = assess("sol", "hus")
    except urllib.error.HTTPError as error:
        print(f"The synthetic voice answered with status {error.code}.", file=sys.stderr)
        return 1
    except (OSError, SpeechUnavailable) as error:
        print(f"The service did not answer: {error}", file=sys.stderr)
        return 1
    accuracy = mistaken.words[0].accuracy if mistaken.words else 0
    print(f"\n'sol' when asked for 'hus': {accuracy:.0f}, should be below 60")
    print(f"{usable} of {len(WORDS)} words can be matched sound by sound")
    return 0


if __name__ == "__main__":
    sys.exit(main())
