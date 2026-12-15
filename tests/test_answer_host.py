from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SPEC = importlib.util.spec_from_file_location("answer_host", ROOT / "scripts" / "answer_host.py")
assert SPEC and SPEC.loader
answer_host = importlib.util.module_from_spec(SPEC)
sys.modules["answer_host"] = answer_host
SPEC.loader.exec_module(answer_host)


def test_load_pending_skips_answered_and_dedupes(tmp_path: Path) -> None:
    (tmp_path / "pending.jsonl").write_text(
        "\n".join(
            [
                json.dumps({"key": "k1", "max_tokens": 256, "messages": [{"role": "user", "content": "q1"}]}),
                json.dumps({"key": "k1", "max_tokens": 256, "messages": [{"role": "user", "content": "q1"}]}),
                json.dumps({"key": "k2", "max_tokens": 256, "messages": [{"role": "user", "content": "q2"}]}),
            ]
        )
        + "\n",
        encoding="utf-8",
    )
    (tmp_path / "answers_old.jsonl").write_text(
        json.dumps({"key": "k1", "text": "Answer: Yes\nEvidence: [1]"}) + "\n", encoding="utf-8"
    )
    done = answer_host.load_answered_keys(tmp_path)
    assert done == {"k1"}
    rows = answer_host.load_pending(tmp_path, done)
    assert [r["key"] for r in rows] == ["k2"]
    forced = answer_host.load_pending(tmp_path, done, force=True)
    assert [r["key"] for r in forced] == ["k1", "k2"]


def test_normalize_response_keeps_or_wraps_format() -> None:
    valid = "Answer: Yes\nEvidence: Article [1] confirms."
    assert answer_host.normalize_response(valid) == valid
    assert answer_host.normalize_response("Answer: No") == "Answer: No\nEvidence: none"
    assert answer_host.normalize_response("Google") == "Answer: Google\nEvidence: none"
