"""Puts the learner's own people and places into sentences.

A template names what it needs: "Jag heter {name}." Where the base language needs a gender, it gives
both forms, as in "{neighbour:ein Nachbar|eine Nachbarin}". In "{name}s", the s of the genitive is left
out after a name that already ends with that sound: "Annas", but "Jonas".
"""

import re
from collections.abc import Mapping
from typing import Any, NamedTuple

TEMPLATE = re.compile(r"\{(\w+)(?::([^{}|]*)\|([^{}|]*))?\}(s\b)?")
# Letters of any language, with single spaces, hyphens or apostrophes in between.
VALUE = re.compile(r"[^\W\d_]+(?:[ \-'’][^\W\d_]+)*")
MAX_VALUE_LENGTH = 30


class Value(NamedTuple):
    text: str
    pronoun: str | None = None


def is_plain(text: str) -> bool:
    """Names end up in sentences, in questions to a speech service, and on other pages."""
    return len(text) <= MAX_VALUE_LENGTH and VALUE.fullmatch(text) is not None


def fill(data: Any, values: Mapping[str, Value], feminine: str) -> Any:
    """Fills templates in a whole tree of lists and mappings. Unknown names are left for the pack check."""
    if isinstance(data, str):
        return TEMPLATE.sub(lambda m: _replacement(m, values, feminine), data) if "{" in data else data
    if isinstance(data, list):
        return [fill(item, values, feminine) for item in data]
    if isinstance(data, dict):
        return {key: fill(item, values, feminine) for key, item in data.items()}
    return data


def _replacement(match: re.Match[str], values: Mapping[str, Value], feminine: str) -> str:
    name, other, female, genitive = match.groups()
    value = values.get(name)
    if value is None:
        return match.group(0)
    if other is None:
        return value.text + (genitive if genitive and value.text[-1].lower() not in "sxz" else "")
    return (female if value.pronoun == feminine else other) + (genitive or "")
