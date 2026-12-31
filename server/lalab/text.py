"""Text normalisation shared by packs and grading."""

import re
import unicodedata

_REPLACE = str.maketrans({"\u2019": "'", "\u2018": "'", "\u2010": "-", "\u2011": "-", "\u00ad": None})
_PUNCTUATION = re.compile(r"[^\w\s'\-]", re.UNICODE)


def normalise(text: str) -> str:
    """Lower case, composed letters, no punctuation, single spaces."""
    composed = unicodedata.normalize("NFC", text).translate(_REPLACE).casefold()
    return " ".join(_PUNCTUATION.sub(" ", composed).split())


def tokens(text: str) -> list[str]:
    return normalise(text).split()
