"""Bulk approval, the filtered inbox list, /api/proof and the 30 s cache. No HydraDB: the harness uses FakeSystem."""

from __future__ import annotations

import json

import pytest
from fastapi.testclient import TestClient

from provenant import audit, preference_logger
from provenant.api import server
from provenant.harness import Harness
from provenant.store import DISPOSITIONS, Store
from tests.fakes import FakeSystem

GOOD = {"disposition": "APPROVE_RELEASE", "reviewer_id": "a.reviewer", "rationale": "Checked each draft by hand.",
        "human_confirmed": True}


@pytest.fixture
def api(tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(audit, "AUDIT_PATH", tmp_path / "audit.jsonl")
    h = Harness(FakeSystem(), store=Store(tmp_path / "state.db"))  # type: ignore[arg-type]
    monkeypatch.setitem(server.STATE, "harness", h)
    server._TTL.clear()
    return TestClient(server.app), h


def _open(h: Harness, n: int, tier: str = "HIGH", rule: str = "POL-001", word: str = "alpha") -> list[str]:
    return [h.store.open_ticket(None, tier, [rule], f"{word} case {i}", {"question": "q", "draft": f"draft {i}"})
            for i in range(n)]


def test_approve_release_is_a_disposition_and_the_old_four_remain() -> None:
    assert "APPROVE_RELEASE" in DISPOSITIONS and len(DISPOSITIONS) == 5
    assert {"CLOSE_FALSE_POSITIVE", "ENHANCED_MONITORING", "ESCALATE_REGULATORY_LEGAL", "REJECT_OR_EXIT"} <= set(
        DISPOSITIONS)


def test_bulk_approves_n_with_one_audit_record_and_one_preference_pair_each(api) -> None:  # type: ignore[no-untyped-def]
    c, h = api
    ids = _open(h, 12)
    r = c.post("/api/decisions/bulk", json={"ids": ids, **GOOD})
    assert r.status_code == 200 and r.json() == {"done": 12, "failed": []}
    assert all(t["status"] == "DECIDED" and t["disposition"] == "APPROVE_RELEASE" for t in h.store.tickets("DECIDED"))
    recs = [json.loads(x) for x in (audit.AUDIT_PATH).read_text(encoding="utf-8").splitlines()]
    assert [x["event_type"] for x in recs].count("ticket.disposed") == 12
    assert audit.verify()["ok"] is True  # the hash chain still verifies
    pairs, bad = preference_logger.read_pairs()
    assert len(pairs) == 12 and bad == 0 and {p["source_event"] for p in pairs} == {"human_disposition"}


def test_bulk_partial_failure_reports_each_bad_id(api) -> None:  # type: ignore[no-untyped-def]
    c, h = api
    ids = _open(h, 3)
    h.record_disposition(ids[0], "CLOSE_FALSE_POSITIVE", "a.reviewer", "Closed earlier by a person.", True)
    out = c.post("/api/decisions/bulk", json={"ids": [*ids, "TKT-NOPE"], **GOOD}).json()
    assert out["done"] == 2
    assert {f["id"] for f in out["failed"]} == {ids[0], "TKT-NOPE"}
    assert any("already DECIDED" in f["error"] for f in out["failed"])
    assert any("unknown" in f["error"] for f in out["failed"])
    assert audit.verify()["ok"] is True


@pytest.mark.parametrize("override", [
    {"reviewer_id": "claude-agent"}, {"reviewer_id": "GPT reviewer"}, {"human_confirmed": False},
    {"rationale": "short"}, {"disposition": "APPROVE_EVERYTHING"}])
def test_bulk_rejects_ai_reviewers_and_bad_input_and_decides_nothing(api, override) -> None:  # type: ignore[no-untyped-def]
    c, h = api
    ids = _open(h, 2)
    r = c.post("/api/decisions/bulk", json={"ids": ids, **{**GOOD, **override}})
    assert r.status_code == 422
    assert [t["status"] for t in h.store.tickets(None)] == ["PENDING", "PENDING"]


def test_bulk_caps_one_call_at_500_ids(api) -> None:  # type: ignore[no-untyped-def]
    c, h = api
    assert c.post("/api/decisions/bulk", json={"ids": [f"T{i}" for i in range(501)], **GOOD}).status_code == 422
    out = c.post("/api/decisions/bulk", json={"ids": [f"T{i}" for i in range(500)], **GOOD}).json()
    assert out["done"] == 0 and len(out["failed"]) == 500


def test_decisions_list_filters_pages_and_counts(api) -> None:  # type: ignore[no-untyped-def]
    c, h = api
    _open(h, 5, "HIGH", "POL-001", "alpha")
    _open(h, 3, "CRITICAL", "POL-003", "bravo")
    r = c.get("/api/decisions").json()
    assert r["total"] == 8 and len(r["items"]) == 8
    assert r["counts"] == {"by_risk": {"HIGH": 5, "CRITICAL": 3}, "by_rule": {"POL-001": 5, "POL-003": 3}}
    assert {"id", "summary", "rules", "data", "waiting_hours", "risk_tier"} <= r["items"][0].keys()
    assert c.get("/api/decisions?risk=critical").json()["total"] == 3
    assert c.get("/api/decisions?rule=POL-001").json()["total"] == 5
    assert c.get("/api/decisions?q=bravo").json()["total"] == 3
    page = c.get("/api/decisions?limit=2&offset=6").json()
    assert page["total"] == 8 and len(page["items"]) == 2
    assert len(c.get("/api/decisions?limit=9999").json()["items"]) == 8  # clamped to 500, not an error
    # facet counts ignore the risk filter so the chips stay usable
    assert c.get("/api/decisions?risk=CRITICAL").json()["counts"]["by_risk"] == {"HIGH": 5, "CRITICAL": 3}
    c.post("/api/decisions/bulk", json={"ids": [t["id"] for t in c.get("/api/decisions?q=bravo").json()["items"]],
                                        **GOOD})
    assert c.get("/api/decisions").json()["total"] == 5
    assert c.get("/api/decisions?status=ALL").json()["total"] == 8
    assert c.get("/api/decisions?status=DECIDED").json()["items"][0]["disposition"] == "APPROVE_RELEASE"


def test_proof_never_fakes_a_missing_file_and_picks_the_headline_split(api, tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    c, _ = api
    res = tmp_path / "results"
    monkeypatch.setattr(server, "get_settings", lambda: type("S", (), {"results_dir": res})())
    empty = c.get("/api/proof").json()
    assert empty == {"ready": False, "benchmark": None, "brutal": None, "personas": None, "models": [],
                     "updated": None}
    (res / "models").mkdir(parents=True)
    (res / "brutal").mkdir()
    (res / "metrics.json").write_text(json.dumps({
        "splits": {"small": {"ours": {"n": 10}}, "big": {"ours": {"n": 90}}},
        "comparisons": {"big": {"x": 1}}}), encoding="utf-8")
    (res / "brutal" / "scorecard.json").write_text('{"after_haiku": {"wrong": 7}}', encoding="utf-8")
    (res / "models" / "a.json").write_text(json.dumps({"system": "provenant", "model": "haiku", "wrong": 7}),
                                           encoding="utf-8")
    (res / "models" / "junk.json").write_text("not json", encoding="utf-8")
    server._TTL.clear()
    got = c.get("/api/proof").json()
    assert got["ready"] is True and got["benchmark"]["split"] == "big" and got["benchmark"]["comparisons"] == {"x": 1}
    assert got["brutal"] == {"after_haiku": {"wrong": 7}} and got["personas"] is None
    assert [m["model"] for m in got["models"]] == ["haiku"] and got["updated"]
    (res / "metrics.json").write_text(json.dumps({"splits": {
        "big": {"ours": {"n": 90}}, "test_2356_sample500_seed42": {"ours": {"n": 1}}}}), encoding="utf-8")
    server._TTL.clear()
    assert c.get("/api/proof").json()["benchmark"]["split"] == "test_2356_sample500_seed42"


def test_activity_and_proof_are_cached_for_30_seconds_and_a_decision_clears_it(api, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    c, h = api
    calls = {"n": 0}

    def fake() -> dict:
        calls["n"] += 1
        return {"n": calls["n"]}

    monkeypatch.setattr(server, "_activity", fake)
    assert [c.get("/api/activity").json()["n"] for _ in range(3)] == [1, 1, 1]
    (tid,) = _open(h, 1)
    c.post(f"/api/decisions/{tid}/disposition", json={
        "disposition": "APPROVE_RELEASE", "reviewer_id": "a.reviewer", "rationale": "Looks right to me.",
        "human_confirmed": True})
    assert c.get("/api/activity").json()["n"] == 2
