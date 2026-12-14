"""Harness²-style refinement: Propose (candidates) -> Probe (deterministic scores) -> Select, plus the library."""

import pytest

from provenant import audit, preference_logger, refine
from provenant.harness import Harness, HarnessError
from provenant.store import Store
from tests.fakes import FakeSystem


@pytest.fixture
def h(tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(audit, "AUDIT_PATH", tmp_path / "audit.jsonl")
    monkeypatch.setattr(refine, "LIBRARY_PATH", tmp_path / "lib.json")
    return Harness(FakeSystem(), store=Store(tmp_path / "s.db"))  # type: ignore[arg-type]


async def test_cited_draft_beats_fabricated_one_and_library_learns(h) -> None:  # type: ignore[no-untyped-def]
    start = await h.refine_start("Where did Acme open an office?", k=2)
    ids = [c["id"] for c in start["candidates"]]
    assert len(ids) == 4 and start["llm_tokens_used"] == 0
    drafts = {
        ids[0]: "Answer: Austin\nEvidence: Acme opened a new office in Austin [1].",
        ids[1]: "Answer: Dallas\nEvidence: Acme opened an office in Dallas [9].",  # cites a record that does not exist
    }
    out = h.refine_select(start["session_id"], drafts)
    assert out["winner"] == ids[0]
    assert out["scores"][ids[0]]["score"] > out["scores"][ids[1]]["score"]
    assert out["contrast"] and audit.verify()["ok"]
    assert preference_logger.stats()["by_event"].get("refine_selection") == 1
    lib = refine._library(refine.LIBRARY_PATH)
    assert sum(lib["general"]["wins"].values()) == 1


def test_domain_winner_moves_first_after_enough_wins(tmp_path) -> None:
    path = tmp_path / "lib.json"
    q = "Is the supplier on a sanctions list?"
    for _ in range(refine.MIN_WINS):
        refine.record_win(q, "dom_precision", path)
    assert refine.ranked_candidates(q, 2, path)[0] == "dom_precision"
    assert refine.ranked_candidates("Who won the match?", 2, path)[0] == "inv_steps"  # other domains unaffected


async def test_select_needs_two_drafts(h) -> None:  # type: ignore[no-untyped-def]
    start = await h.refine_start("Where did Acme open an office?")
    with pytest.raises(HarnessError):
        h.refine_select(start["session_id"], {start["candidates"][0]["id"]: "Answer: Austin\nEvidence: x [1]."})
