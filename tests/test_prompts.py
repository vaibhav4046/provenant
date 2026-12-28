"""A published prompt version never changes. A change needs a new version and a new pin."""

from __future__ import annotations

import json

from provenant import generator, prompts


def test_every_published_prompt_matches_its_pin() -> None:
    lock = json.loads((prompts.HERE / "lock.json").read_text(encoding="utf-8"))
    files = {p.stem: prompts.sha(p.read_text(encoding="utf-8").strip()) for p in prompts.HERE.glob("*.txt")}
    files |= {f"generate.{v}": prompts.sha(text) for v, text in generator.GEN_SYSTEMS.items()}
    files["second_look.v1"] = prompts.sha(generator.SECOND_LOOK_NOTE)
    assert files == lock, "a published prompt changed: add a new version file instead, then pin it in lock.json"


def test_active_prompts_exist_and_are_pinned() -> None:
    lock = json.loads((prompts.HERE / "lock.json").read_text(encoding="utf-8"))
    for name, tag in prompts.active().items():
        version, digest = tag.split(":")
        assert lock[f"{name}.{version}"] == digest
