"""Lessons need enough verified events; one or two events never become advice."""

import importlib.util
from pathlib import Path

from provenant import preference_logger

spec = importlib.util.spec_from_file_location("compose_lessons", Path("scripts/compose_lessons.py"))
cl = importlib.util.module_from_spec(spec)
spec.loader.exec_module(cl)  # type: ignore[union-attr]


def test_lesson_appears_only_with_enough_evidence(tmp_path, monkeypatch):
    monkeypatch.chdir(Path(__file__).resolve().parents[1])
    monkeypatch.setattr(cl, "Store", lambda: type("S", (), {"_x": lambda self, *a: []})())
    for i in range(2):
        preference_logger.log_pair("citation_repair", f"p{i}", "ok [1]", "bad [9]", "h", ["POL-006"])
    text, stats = cl.compose()
    assert "No lesson has enough evidence yet." in text and stats["lessons"] == 0
    preference_logger.log_pair("citation_repair", "p3", "ok [1]", "bad [9]", "h", ["POL-006"])
    text, stats = cl.compose()
    assert "**POL-006** (3 corrected drafts)" in text and stats["lessons"] == 1
