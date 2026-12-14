"""Governance + harness: turbo clears verified LOW only; nothing bypasses HIGH/CRITICAL, broken citations or
unanswerable graphs; policy re-ingest is idempotent; audit tampering is caught. No HydraDB, no LLM key."""

from __future__ import annotations

import pytest

from provenant import audit, harness
from provenant.governance import Evidence, decide
from provenant.harness import Harness
from provenant.store import Store
from tests.fakes import FakeSystem


@pytest.fixture
def h(tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(audit, "AUDIT_PATH", tmp_path / "audit.jsonl")
    monkeypatch.setattr(harness, "CUSTOM_POLICY_DIR", tmp_path / "custom")
    monkeypatch.setattr(harness, "_KEY_FILE", tmp_path / ".key")
    return Harness(FakeSystem(), store=Store(tmp_path / "state.db"))  # type: ignore[arg-type]


def test_turbo_clears_verified_low() -> None:
    ev = Evidence(
        {"verdict": "answerable"}, [{"rel": "LOCATED_IN", "current": True}], ["Acme opened an office."], {"ok": True}
    )
    assert decide(ev, "turbo").action == "AUTO_CLEARED"
    assert decide(ev, "standard").action == "HUMAN_APPROVAL_REQUIRED"


@pytest.mark.parametrize(
    "edges,texts,rule",
    [
        ([{"rel": "SUED", "current": True}], [""], "POL-001"),
        ([{"rel": "ACQUIRED", "current": True}], [""], "POL-002"),
        ([], ["The CEO resigned last week."], "POL-003"),
        ([], ["The company announced layoffs."], "POL-004"),
        ([{"rel": "CEO_OF", "current": False, "src": "a", "dst": "b"}], [""], "POL-005"),
    ],
)
def test_turbo_never_bypasses_rules(edges, texts, rule) -> None:  # type: ignore[no-untyped-def]
    d = decide(Evidence({"verdict": "answerable"}, edges, texts, {"ok": True}), "turbo")
    assert d.action == "HUMAN_APPROVAL_REQUIRED" and rule in d.triggered_rules


def test_unanswerable_abstains_and_broken_citation_quarantines() -> None:
    assert decide(Evidence({"verdict": "not_answerable"}), "turbo").action == "ABSTAINED_INSUFFICIENT_EVIDENCE"
    d = decide(Evidence({"verdict": "answerable"}, [], ["x"], {"ok": False, "unknown": [99]}), "turbo")
    assert d.action == "HUMAN_APPROVAL_REQUIRED" and d.risk_tier == "CRITICAL" and "POL-006" in d.triggered_rules


async def test_zero_key_loop_clean_auto_clears(h) -> None:  # type: ignore[no-untyped-def]
    prep = await h.prepare_evidence("Where did Acme open an office?", mode="turbo")
    assert prep["status"] == "READY_FOR_HOST_SYNTHESIS" and prep["llm_tokens_used"] == 0
    assert '<untrusted_evidence id="1">' in prep["compact_evidence_packet"]
    res = h.verify_and_commit(prep["bundle_id"], "Answer: Austin\nEvidence: Acme opened an office in Austin [1].")
    assert res["decision"]["action"] == "AUTO_CLEARED" and res["execution_directive"] == "PROCEED_AUTONOMOUSLY"
    assert audit.verify()["ok"]


async def test_ceo_change_hard_locks_with_temporal_alert(h) -> None:  # type: ignore[no-untyped-def]
    prep = await h.prepare_evidence("Who is the CEO of Acme?", mode="turbo")
    assert prep["temporal_alerts"] and "->" in prep["temporal_alerts"][0]
    res = h.verify_and_commit(prep["bundle_id"], "Answer: new\nEvidence: The new CEO took over [1].")
    assert res["decision"]["action"] == "HUMAN_APPROVAL_REQUIRED" and res["ticket_id"]


async def test_cache_hit_and_policy_epoch_invalidation(h) -> None:  # type: ignore[no-untyped-def]
    q = "Where did Acme open an office?"
    a = await h.prepare_evidence(q)
    b = await h.prepare_evidence(q)
    assert a["cache"] == "miss" and b["cache"] == "hit"
    pol = "## Rule POL-101: Office moves\n- **Rule ID:** `POL-101`\n- **Severity:** `HIGH`\n- **Keywords:** office\n"
    assert h.ingest_policy(pol, "office.md")["changed"] is True
    assert h.ingest_policy(pol, "office.md")["changed"] is False  # idempotent re-ingest
    c = await h.prepare_evidence(q)
    assert c["cache"] == "miss" and "POL-101" in c["pre_governance_flags"]["triggered_rules"]


def test_audit_tamper_detected_with_line_number(tmp_path) -> None:  # type: ignore[no-untyped-def]
    p = tmp_path / "a.jsonl"
    for i in range(5):
        audit.append("e", "t", {"i": i}, path=p)
    assert audit.verify(p)["ok"]
    lines = p.read_text().splitlines()
    lines[2] = lines[2].replace('"i":2', '"i":7')
    p.write_text("\n".join(lines) + "\n")
    rep = audit.verify(p)
    assert not rep["ok"] and rep["broken_line"] == 3
