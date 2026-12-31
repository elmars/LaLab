"""The one shape every exercise has, whatever it was built from."""

from dataclasses import dataclass, field


@dataclass(frozen=True, slots=True)
class Exercise:
    id: str
    type: str
    kind: str
    item_id: str
    skill: str
    prompt: str
    accept: tuple[str, ...]
    choices: tuple[str, ...] = ()
    errors: dict[str, str] = field(default_factory=dict)
    tag_messages: dict[str, str] = field(default_factory=dict)
    distinct_letters: str = ""
    audio: str | None = None
