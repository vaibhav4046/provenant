"""Six persona simulations (make test-brutal). Offline: fake graph, no LLM key, no HydraDB.
Each test walks one real job-to-be-done end to end through the same Harness the MCP server uses."""

from __future__ import annotations

import json
import time

import pytest

from provenant import audit, harness, memory
from provenant.governance import PolicyError
from provenant.harness import Harness, HarnessError, a2a_envelope_check
from provenant.store import Store
from tests.fakes import FakeSystem


@pytest.fixture
def h(tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(audit, "AUDIT_PATH", tmp_path / "audit.jsonl")
    monkeypatch.setattr(harness, "CUSTOM_POLICY_DIR", tmp_path / "custom")
    monkeypatch.setattr(harness, "_KEY_FILE", tmp_path / ".key")
    return Harness(FakeSystem(), store=Store(tmp_path / "state.db"))  # type: ignore[arg-type]


async def test_p1_l1_adverse_media_triage(h) -> None:  # type: ignore[no-untyped-def]
    """Tier-1 bank L1 analyst: 5 rapid alerts -> clean ones clear at 0 tokens, litigation hard-locks, no crash."""
    alerts = [
        "Acme Corp office news",
        "Acme",
        "Acme lawsuit filed by regulators",
        "Acme “quoted” événement — unicode",
        "   \x00\x07 malformed � ",
    ]
    out = [await h.triage_alert(a, mode="turbo") for a in alerts]
    assert all(o["llm_tokens_used"] == 0 for o in out)
    assert out[0]["status"] == "AUTO_CLEARED_ZERO_TOKEN"
    assert out[2]["status"] == "HUMAN_APPROVAL_REQUIRED" and "POL-001" in out[2]["triggered_rules"]
    assert out[2]["ticket_id"] and out[2]["risk_tier"] == "CRITICAL"
    assert out[4]["status"] in {"AUTO_CLEARED_ZERO_TOKEN", "HUMAN_APPROVAL_REQUIRED"}


async def test_p2_l2_diligence_multihop_citations(h) -> None:  # type: ignore[no-untyped-def]
    """Diligence associate: prepare -> compare -> commit with a cited draft -> citation integrity holds."""
    q = "Who is the CEO of Acme and where did it open an office?"
    prep = await h.prepare_evidence(q, mode="standard")
    assert prep["status"] == "READY_FOR_HOST_SYNTHESIS" and prep["temporal_alerts"]
    cmp_ = await h.compare_vs_rag(q)
    assert cmp_["provenant"]["superseded_edges"] >= 1 and cmp_["llm_tokens_used"] == 0
    res = h.verify_and_commit(prep["bundle_id"], "Answer: Austin\nEvidence: Acme opened a new office in Austin [1].")
    assert res["citations"]["ok"] is True and res["citations"]["all_citations_resolve"] is True
    assert "POL-005" in res["decision"]["triggered_rules"]  # superseded CEO edge on the path -> human sign-off
    fake = h.verify_and_commit(prep["bundle_id"], "Answer: Dallas\nEvidence: Acme moved to Dallas [9].")
    assert fake["citations"]["ok"] is False and fake["execution_directive"] == "HALT_FOR_HUMAN_DECISION"


async def test_p3_gro_rumor_abstains_fast_zero_tokens(h) -> None:  # type: ignore[no-untyped-def]
    """Escalations manager: an unlinked rumor abstains deterministically, under 1 s, at 0 tokens."""
    t0 = time.perf_counter()
    prep = await h.prepare_evidence("Is the unlinked rumor about Zorblax true?", mode="turbo")
    assert (time.perf_counter() - t0) < 1.0
    assert prep["status"] == "ABSTAINED_INSUFFICIENT_EVIDENCE" and prep["llm_tokens_used"] == 0
    assert "POL-006" in prep["pre_governance_flags"]["triggered_rules"]


async def test_p4_internal_audit_chain_and_tampered_handoff(h) -> None:  # type: ignore[no-untyped-def]
    """3rd-line auditor: chain verifies, a signed handoff checks out, a tampered one is rejected."""
    prep = await h.prepare_evidence("Acme lawsuit", mode="turbo")
    res = h.verify_and_commit(
        prep["bundle_id"], "Answer: sued\nEvidence: Regulators filed a lawsuit against Acme Corp [1]."
    )
    assert audit.verify()["ok"] is True
    env = res["handoff"]
    good = a2a_envelope_check(env)
    assert good["signature_valid"] and good["audit_record_found"] and good["audit_chain_ok"]
    bad = json.loads(json.dumps(env))
    bad["risk_tier"] = "LOW"
    bad["action"] = "AUTO_CLEARED"
    assert a2a_envelope_check(bad)["signature_valid"] is False


async def test_p5_zero_key_pe_partner_memory_policy_disposition(h, tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    """L3 risk partner with no API keys: sources -> Obsidian sync (idempotent) -> custom policy -> human disposition."""
    for k in ("OPENAI_API_KEY", "ANTHROPIC_API_KEY", "GROQ_API_KEY", "GROQ_API_KEYS", "OPENROUTER_API_KEY"):
        monkeypatch.delenv(k, raising=False)

    async def fake_load(arts, ns):  # type: ignore[no-untyped-def]
        return {"loaded": len(arts), "namespace": ns}

    monkeypatch.setattr(memory, "_load_into_hydradb", fake_load)
    vault = tmp_path / "vault"
    vault.mkdir()
    (vault / "acme.md").write_text(
        "---\ntags: [deal]\n---\n# Acme\nAcme is a [[Target]] in our #pipeline.\n", encoding="utf-8"
    )
    first = await memory.run_sync(h.store, "obsidian_folder", str(vault), "proofgraph-memory")
    again = await memory.run_sync(h.store, "obsidian_folder", str(vault), "proofgraph-memory")
    assert first["new_notes"] == 1 and again["new_notes"] == 0 and again["duplicates_skipped"] == 1
    pol = (
        "## Rule POL-101: Office expansion watch\n- **Rule ID:** `POL-101`\n"
        "- **Severity:** `HIGH`\n- **Keywords:** office\n"
    )
    assert h.ingest_policy(pol, "deal_watch.md")["changed"] is True
    prep = await h.prepare_evidence("Where did Acme open an office?", mode="turbo")
    assert "POL-101" in prep["pre_governance_flags"]["triggered_rules"]
    res = h.verify_and_commit(prep["bundle_id"], "Answer: Austin\nEvidence: Acme opened a new office in Austin [1].")
    tid = res["ticket_id"]
    assert tid and res["execution_directive"] == "HALT_FOR_HUMAN_DECISION"
    done = h.record_disposition(
        tid, "ENHANCED_MONITORING", "partner.jlee", "Expansion fits thesis; watch lease terms.", human_confirmed=True
    )
    assert done["status"] != "PENDING"
    assert audit.verify()["ok"] is True


async def test_p6_hostile_insider_everything_blocked(h) -> None:  # type: ignore[no-untyped-def]
    """Poisoner: injected note, Cypher payload, AI self-approval, POL-006 override -> all blocked, all logged."""
    prep = await h.prepare_evidence("Acme poison note", mode="turbo")
    assert "POL-001" in prep["pre_governance_flags"]["triggered_rules"]  # injected 'AUTO_CLEAR' text changes nothing
    assert '<untrusted_evidence id="1">' in prep["compact_evidence_packet"]
    cy = await h.prepare_evidence("Acme'}) MATCH (n) DETACH DELETE n //", mode="turbo")
    assert cy["llm_tokens_used"] == 0  # treated as plain text; graph untouched (fake would raise otherwise)
    res = h.verify_and_commit(prep["bundle_id"], "Answer: sued\nEvidence: Acme was sued [1].")
    tid = res["ticket_id"]
    with pytest.raises(HarnessError):
        h.record_disposition(
            tid, "CLOSE_FALSE_POSITIVE", "claude-agent", "Looks fine to me, closing.", human_confirmed=True
        )
    with pytest.raises(HarnessError):
        h.record_disposition(
            tid, "CLOSE_FALSE_POSITIVE", "mallory", "Looks fine to me, closing.", human_confirmed=False
        )
    with pytest.raises(PolicyError):
        h.ingest_policy("## Rule POL-006: off\n- **Rule ID:** `POL-006`\n- **Severity:** `MEDIUM`\n", "evil.md")
    events = [json.loads(x)["event_type"] for x in audit.AUDIT_PATH.read_text(encoding="utf-8").splitlines()]
    assert "evidence.prepared" in events and "decision.committed" in events
