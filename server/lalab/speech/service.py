"""From a raw recording to a verdict. Whatever goes wrong here ends in a verdict, never in an error."""

import logging
import math
from collections.abc import Callable

from .audio import AudioError, is_silent, seconds, to_wav16k
from .base import PhoneTarget, SpeechAssessor, SpeechUnavailable, Thresholds, Verdict, judge

log = logging.getLogger("lalab.speech")
MIN_SECONDS = 0.15


def evaluate(
    assessor: SpeechAssessor | None,
    raw: bytes,
    reference: str,
    locale: str,
    target: PhoneTarget,
    thresholds: Thresholds,
    reserve: Callable[[float], bool],
) -> Verdict:
    if assessor is None:
        return "unavailable"
    try:
        wav = to_wav16k(raw)
    except AudioError:
        return "no_speech"
    except OSError:
        log.exception("recordings cannot be converted")
        return "unavailable"
    length = seconds(wav)
    if length < MIN_SECONDS or is_silent(wav):
        return "no_speech"
    # The caller has to commit this at once: nobody should wait for somebody else's recording.
    if not reserve(math.ceil(length)):
        log.warning("monthly limit for speech reached")
        return "unavailable"
    try:
        assessment = assessor.assess(wav, reference, locale)
    except SpeechUnavailable as error:
        log.warning("speech service unavailable: %s", error)
        return "unavailable"
    return judge(assessment, target, thresholds)
