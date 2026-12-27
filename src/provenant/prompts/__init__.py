"""Versioned prompts. One file per version: `<name>.<version>.txt`. A published version never changes.

`lock.json` pins the SHA-256 of each version, and tests/test_prompts.py fails when a pinned text changes.
To change a prompt: add a new version file, point VERSIONS at it, pin it, and run the evaluation gate.
"""

from __future__ import annotations

import hashlib
from pathlib import Path

HERE = Path(__file__).parent
VERSIONS = {"agent_plan": "v1", "agent_refine": "v1"}


def sha(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()[:12]


def load(name: str, version: str | None = None) -> str:
    path = HERE / f"{name}.{version or VERSIONS[name]}.txt"
    # Universal newlines: the same text (and the same hash) on a Windows checkout and on Linux CI.
    return path.read_text(encoding="utf-8").strip()


def active() -> dict[str, str]:
    """{name: "version:sha"} of the prompts in use. It goes into run fingerprints and traces."""
    return {name: f"{v}:{sha(load(name))}" for name, v in sorted(VERSIONS.items())}
