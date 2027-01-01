"""From a raw recording to a verdict. Whatever goes wrong here ends in a verdict, never in an error."""

import logging
import math
from collections.abc import Callable, Sequence
from collections.abc import Set as AbstractSet

from .audio import AudioError, is_silent, seconds, to_wav16k
from .base import Expected, Feedback, SpeechAssessor, SpeechUnavailable, judge

log = logging.getLogger("lalab.speech")
MIN_SECONDS = 0.15


def evaluate(
    assessor: SpeechAssessor | None,
    raw: bytes,
    reference: str,
    locale: str,
    expected: Sequence[Expected],
    reserve: Callable[[float], bool],
    switched_off: AbstractSet[str] = frozenset(),
) -> Feedback:
    if assessor is None:
        return Feedback("unavailable")
    try:
        wav = to_wav16k(raw)
    except AudioError:
        return Feedback("no_speech")
    except OSError:
        log.exception("recordings cannot be converted")
        return Feedback("unavailable")
    length = seconds(wav)
    if length < MIN_SECONDS or is_silent(wav):
        return Feedback("no_speech")
    # The caller has to commit this at once: nobody should wait for somebody else's recording.
    if not reserve(math.ceil(length)):
        log.warning("monthly limit for speech reached")
        return Feedback("unavailable")
    try:
        assessment = assessor.assess(wav, reference, locale)
    except SpeechUnavailable as error:
        log.warning("speech service unavailable: %s", error)
        return Feedback("unavailable")
    return judge(assessment, expected, switched_off)
