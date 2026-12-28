"""The keyword baseline compares with the main run only, not with later runs in the same file."""

from __future__ import annotations

import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from keyword_baseline import MAIN_FINGERPRINT, SYSTEMS, main_rows  # noqa: E402


def row(qid: str, fingerprint: str, text: str) -> str:
    return json.dumps({"qid": qid, "fingerprint": fingerprint, "answer": {"text": text}})


def test_a_later_row_from_another_run_does_not_replace_the_main_row() -> None:
    lines = [row("q1", "main", "main answer"), row("q1", "other", "other answer"), row("q2", "other", "x")]
    rows = main_rows(lines, "main")
    assert list(rows) == ["q1"]
    assert rows["q1"]["answer"]["text"] == "main answer"


def test_each_compared_system_has_a_main_fingerprint() -> None:
    assert set(MAIN_FINGERPRINT) == set(SYSTEMS)
