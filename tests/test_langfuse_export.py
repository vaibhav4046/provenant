"""The export must send the same records each time, or Langfuse shows every answer twice."""

from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from langfuse_export import hex_id, missing, run_start_ns  # noqa: E402


def test_ids_and_start_times_do_not_depend_on_the_clock() -> None:
    assert run_start_ns("2026-12-28") == run_start_ns("2026-12-28") == 1_798_416_000 * 1_000_000_000
    assert hex_id(32, "run", "agent", "q1") == hex_id(32, "run", "agent", "q1")
    assert hex_id(32, "run", "agent", "q1") != hex_id(32, "run", "agent", "q2")
    assert hex_id(16, "a", "bc") != hex_id(16, "ab", "c")


def test_only_records_that_are_not_there_are_sent() -> None:
    records = [{"spanId": "a"}, {"spanId": "b"}]
    assert missing(records, "spanId", {"a"}) == [{"spanId": "b"}]
    assert missing(records, "spanId", {"a", "b"}) == []
