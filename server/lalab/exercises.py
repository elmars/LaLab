"""The one shape every exercise has, whatever it was built from."""

from dataclasses import asdict, dataclass, field
from typing import Any, NamedTuple, Self


class ItemKey(NamedTuple):
    """Something with a memory state of its own: one skill of one word, or one grammar pattern."""

    kind: str
    id: str
    skill: str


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

    @property
    def item(self) -> ItemKey:
        return ItemKey(self.kind, self.item_id, self.skill)

    def to_dict(self) -> dict[str, Any]:
        return asdict(self)

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> Self:
        return cls(**data | {"accept": tuple(data["accept"]), "choices": tuple(data["choices"])})

    def public(self) -> dict[str, Any]:
        """What the browser may see before the answer has been given."""
        return {k: getattr(self, k) for k in ("id", "type", "kind", "skill", "prompt", "choices", "audio")}
