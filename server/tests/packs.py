"""Builds small language packs on disk for tests."""

from pathlib import Path

import yaml


def noun(word_id="hus", lesson=1, article="ett", meaning="Haus", **extra):
    return {
        "id": word_id, "lesson": lesson, "text": word_id, "pos": "noun", "article": article,
        "meanings": [meaning], **extra,
    }  # fmt: skip


def base_pack():
    """A minimal pack without any problem. Tests break one thing at a time."""
    words = [
        noun(forms=["huset"]),
        {"id": "jag", "lesson": 1, "text": "jag", "pos": "other", "meanings": ["ich"]},
        {"id": "köpa", "lesson": 1, "text": "köper", "pos": "verb", "meanings": ["kaufen"]},
        {"id": "inte", "lesson": 2, "text": "inte", "pos": "other", "meanings": ["nicht"]},
    ]
    sentences = [
        {"id": f"s{n}", "lesson": 2, "text": "Jag köper inte huset.",
         "translation": "Ich kaufe das Haus nicht.", "source": "author"}
        for n in (1, 2)
    ]  # fmt: skip
    exercises = [
        {
            "id": f"g08-{n:02}", "type": "order", "prompt": "Ich kaufe das Haus nicht.",
            "accept": ["Jag köper inte huset"],
            "errors": [{"answer": "Jag köper huset inte", "tag": "inte_position"}],
            **({"holdout": True} if n > 12 else {}),
        }
        for n in range(1, 15)
    ]  # fmt: skip
    grammar = {
        "id": "g08", "lesson": 2, "title": "Verneinung", "rule": "inte steht direkt nach dem gebeugten Verb.",
        "examples": [{"text": "Jag köper inte huset.", "translation": "Ich kaufe das Haus nicht."}],
        "tags": {"inte_position": "inte steht vor dem Objekt."}, "exercises": exercises,
    }  # fmt: skip
    meta = {
        "id": "sv",
        "name": "Schwedisch",
        "locale": "sv-SE",
        "base_language": "de",
        "distinct_letters": "åäö",
    }
    return {"meta": meta, "words": words, "sentences": sentences, "grammar": [grammar]}


def write_pack(root: Path, data) -> Path:
    (root / "grammar").mkdir(parents=True, exist_ok=True)
    dump = {"pack.yaml": data["meta"], "words.yaml": data["words"], "sentences.yaml": data["sentences"]}
    dump |= {f"grammar/{g['id']}.yaml": g for g in data["grammar"]}
    if "about" in data:
        dump["about.yaml"] = data["about"]
    if "sounds" in data:
        dump["sounds.yaml"] = data["sounds"]
    for name, content in dump.items():
        (root / name).write_text(yaml.safe_dump(content, allow_unicode=True), encoding="utf-8")
    return root
