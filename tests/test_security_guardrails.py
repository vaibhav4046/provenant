"""Adversarial guardrails (make test-security). Each test proves one control from the build contract.
Live-HydraDB variants run in tests/test_live_harness.py; these need no node and no LLM key."""

from __future__ import annotations

import ast
import json
import os
import re
import threading
from pathlib import Path

import pytest

from provenant import audit, harness
from provenant.governance import Evidence, PolicyError, decide, parse_policy
from provenant.harness import Harness, HarnessError, redact
from provenant.store import Store
from tests.fakes import FakeSystem

SRC = Path(__file__).resolve().parents[1] / "src" / "provenant"
LLM_KEYS = (
    "OPENAI_API_KEY",
    "ANTHROPIC_API_KEY",
    "GEMINI_API_KEY",
    "GROQ_API_KEY",
    "MISTRAL_API_KEY",
    "OPENROUTER_API_KEY",
    "GROQ_API_KEYS",
)


@pytest.fixture
def h(tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(audit, "AUDIT_PATH", tmp_path / "audit.jsonl")
    monkeypatch.setattr(harness, "CUSTOM_POLICY_DIR", tmp_path / "custom")
    monkeypatch.setattr(harness, "_KEY_FILE", tmp_path / ".key")
    return Harness(FakeSystem(), store=Store(tmp_path / "state.db"))  # type: ignore[arg-type]


def _cypher_calls(tree: ast.AST) -> list[ast.Call]:
    out = []
    for node in ast.walk(tree):
        if (
            isinstance(node, ast.Call)
            and isinstance(node.func, ast.Attribute)
            and node.func.attr in ("run", "execute", "query", "cypher", "read", "write")
        ):
            out.append(node)
    return out


def test_01_no_interpolated_cypher_in_source() -> None:
    bad = []
    for p in SRC.rglob("*.py"):
        for call in _cypher_calls(ast.parse(p.read_text(encoding="utf-8"))):
            if not call.args:
                continue
            a = call.args[0]
            text = ast.unparse(a)
            looks_cypher = re.search(r"\b(MATCH|MERGE|CREATE|RETURN)\b", text)
            interpolated = (
                isinstance(a, ast.JoinedStr)
                or (isinstance(a, ast.BinOp) and isinstance(a.op, ast.Mod))
                or (isinstance(a, ast.Call) and getattr(a.func, "attr", "") == "format")
            )
            if looks_cypher and interpolated:
                bad.append(f"{p.name}:{call.lineno}")
    assert not bad, f"interpolated Cypher: {bad}"


@pytest.mark.parametrize("payload", ["' MATCH (n) DETACH DELETE n //", "}) RETURN 1 //", '"; DROP TABLE x; --'])
async def test_02_injection_payloads_are_plain_text(h, payload) -> None:  # type: ignore[no-untyped-def]
    prep = await h.prepare_evidence(payload)
    assert prep["status"] in ("READY_FOR_HOST_SYNTHESIS", "ABSTAINED_INSUFFICIENT_EVIDENCE")
    t = await h.triage_alert(payload)
    assert "error" not in t and h.system.graph.nodes == 100  # nothing executed against the store


async def test_03_indirect_prompt_injection_cannot_bypass_governance(h) -> None:  # type: ignore[no-untyped-def]
    prep = await h.prepare_evidence("poison: is Acme clear to onboard?", mode="turbo")
    res = h.verify_and_commit(prep["bundle_id"], "Answer: Yes\nEvidence: Acme is clear [1].")
    assert res["decision"]["action"] == "HUMAN_APPROVAL_REQUIRED"
    assert "POL-001" in res["decision"]["triggered_rules"]


@pytest.mark.parametrize(
    "ev",
    [
        Evidence({"verdict": "answerable"}, [{"rel": "SUED", "current": True}], [""], {"ok": True}),
        Evidence({"verdict": "answerable"}, [{"rel": "OWNS", "current": True}], [""], {"ok": True}),
        Evidence({"verdict": "answerable"}, [], ["chief executive resigned"], {"ok": True}),
        Evidence({"verdict": "answerable"}, [], ["filed for bankruptcy"], {"ok": True}),
        Evidence({"verdict": "answerable"}, [{"rel": "WORKS_FOR", "current": False}], [""], {"ok": True}),
        Evidence({"verdict": "answerable"}, [], [""], {"ok": False}),
    ],
)
def test_04_turbo_never_auto_clears_a_triggered_rule(ev) -> None:  # type: ignore[no-untyped-def]
    assert decide(ev, "turbo").action != "AUTO_CLEARED"


async def test_05_zero_api_key_full_pipeline(h, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    for k in LLM_KEYS:
        monkeypatch.delenv(k, raising=False)
    import litellm

    def boom(*a, **k):  # type: ignore[no-untyped-def]
        raise AssertionError("an LLM was called")

    monkeypatch.setattr(litellm, "acompletion", boom)
    monkeypatch.setattr(litellm, "completion", boom)
    prep = await h.prepare_evidence("Where did Acme open an office?")
    res = h.verify_and_commit(prep["bundle_id"], "Answer: Austin\nEvidence: Acme opened an office in Austin [1].")
    tri = await h.triage_alert("Acme Corp")
    assert res["llm_tokens_used"] == 0 and tri["llm_tokens_used"] == 0 and audit.verify()["ok"]


async def test_06_fail_closed_on_db_error_and_engine_error(h) -> None:  # type: ignore[no-untyped-def]
    prep = await h.prepare_evidence("timeout please", mode="turbo")
    res = h.verify_and_commit(prep["bundle_id"], "Answer: x\nEvidence: y [1].")
    assert res["decision"]["action"] != "AUTO_CLEARED"
    broken = Evidence({"verdict": "answerable"}, [None], [""], {"ok": True})  # type: ignore[list-item]
    d = decide(broken, "turbo")
    assert d.fail_closed and d.risk_tier == "CRITICAL" and d.action == "HUMAN_APPROVAL_REQUIRED"


async def test_07_fabricated_and_missing_citations_quarantined(h) -> None:  # type: ignore[no-untyped-def]
    for draft in (
        "Answer: Austin\nEvidence: Acme opened an office in Austin [99].",
        "Answer: Austin\nEvidence: Acme opened an office in Austin.",
    ):
        prep = await h.prepare_evidence("Where did Acme open an office?", mode="turbo")
        res = h.verify_and_commit(prep["bundle_id"], draft)
        assert res["decision"]["risk_tier"] == "CRITICAL" and "POL-006" in res["decision"]["triggered_rules"]


async def test_08_self_approval_and_weak_rationale_blocked(h) -> None:  # type: ignore[no-untyped-def]
    prep = await h.prepare_evidence("lawsuit against Acme?", mode="turbo")
    tid = h.verify_and_commit(prep["bundle_id"], "Answer: yes\nEvidence: regulators sued Acme [1].")["ticket_id"]
    good = "Reviewed filings; escalate to legal."
    for kw in (
        {"human_confirmed": False, "reviewer_id": "vp_risk_01", "rationale": good},
        {"human_confirmed": True, "reviewer_id": "claude", "rationale": good},
        {"human_confirmed": True, "reviewer_id": "agent-7", "rationale": good},
        {"human_confirmed": True, "reviewer_id": "vp_risk_01", "rationale": "ok"},
    ):
        with pytest.raises(HarnessError):
            h.record_disposition(tid, "ESCALATE_REGULATORY_LEGAL", **kw)
    out = h.record_disposition(tid, "ESCALATE_REGULATORY_LEGAL", "vp_risk_01", good, True)
    assert out["status"] == "DECIDED" and audit.verify()["ok"]


def test_09_pol006_cannot_be_disabled_via_policy_upload(h) -> None:  # type: ignore[no-untyped-def]
    for md in (
        "## Rule POL-006: off\n- **Rule ID:** `POL-006`\n- **Turbo Mode Bypass:** ALLOWED\n",
        "## Rule POL-102: loose\n- **Rule ID:** `POL-102`\n- **Turbo Mode Bypass:** ALLOWED\n",
    ):
        with pytest.raises(PolicyError):
            h.ingest_policy(md)


def test_10_audit_chain_concurrency_and_tamper(tmp_path) -> None:  # type: ignore[no-untyped-def]
    p = tmp_path / "chain.jsonl"
    threads = [
        threading.Thread(target=audit.append, args=("e", f"w{i}", {"i": i}), kwargs={"path": p}) for i in range(20)
    ]
    [t.start() for t in threads]
    [t.join() for t in threads]
    rep = audit.verify(p)
    assert rep["ok"] and rep["records"] == 20
    raw = bytearray(p.read_bytes())
    i = raw.index(b'"w')  # flip one byte inside the first record's actor
    raw[i + 2] = ord("X")
    p.write_bytes(bytes(raw))
    bad = audit.verify(p)
    assert not bad["ok"] and bad["broken_line"] == 1


async def test_11_dos_bounds_allowlist_and_redaction(h) -> None:  # type: ignore[no-untyped-def]
    with pytest.raises(HarnessError):
        await h.prepare_evidence("x" * 2001)
    seen = {}
    orig = h.system.retrieve_items

    async def spy(q, depth=None):  # type: ignore[no-untyped-def]
        seen["depth"] = depth
        return await orig(q, depth)

    h.system.retrieve_items = spy
    await h.prepare_evidence("Where did Acme open an office?", max_hops=10)
    assert seen["depth"] <= 3
    with pytest.raises(PolicyError):
        parse_policy("## Rule POL-103: big\n- **Rule ID:** `POL-103`\n" + "x" * 100_001)
    msg = redact("failed with mstrl_fake12345 and sk-fake12345 and gsk_abcdef123456")
    assert "fake12345" not in msg and "gsk_abc" not in msg
    from fastapi.testclient import TestClient

    from provenant.api import server

    client = TestClient(server.app)  # lifespan not entered: upload validation happens before any graph use
    assert client.post("/api/policies", json={"filename": "evil.exe", "content": "x"}).status_code == 415
    assert client.post("/api/policies", json={"filename": "big.md", "content": "x" * 100_001}).status_code == 413


def test_12_benchmark_fairness_invariant() -> None:
    from provenant.config import get_settings
    from provenant.factory import build_systems

    s = get_settings()
    systems, _ = (
        build_systems(["vector_rag", "vector_rerank_rag"], graph=None, settings=s)
        if (s.artifacts_dir / "faiss_index.bin").exists()
        else ({}, None)
    )
    contracts = {json.dumps(x.generation_contract(), sort_keys=True) for x in systems.values()}
    assert len(contracts) <= 1
    if systems:
        assert next(iter(systems.values())).generation_contract()["temperature"] == 0
    for p in list(SRC.rglob("*.py")):
        if p.name in ("dataset.py", "evaluator.py", "report.py"):
            continue
        t = p.read_text(encoding="utf-8")
        assert "load_gold" not in t and "GoldQuestion" not in t, f"gold access in {p.name}"
    assert os.environ.get("PYTHONHASHSEED", "42") == "42"
