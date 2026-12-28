"""Dynamic policy engine tests: JSON rules, draft/regex checks, pack toggles, simulator, and FastAPI routes."""

from __future__ import annotations

import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from provenant import audit, governance, harness
from provenant.api import server
from provenant.governance import (
    Evidence,
    PolicyError,
    decide,
    load_custom_rules,
    pack_settings,
    parse_policy,
    set_pack_enabled,
    simulate_policies,
)
from provenant.store import Store


def test_json_custom_rule_draft_keywords_and_regex(tmp_path: Path) -> None:
    payload = json.dumps(
        {
            "rules": [
                {
                    "rule_id": "POL-140",
                    "title": "Crypto mixer or ECCN code",
                    "severity": "CRITICAL",
                    "framework": "FATF Rec. 15",
                    "citation": "Custom test",
                    "keywords": ["tornado cash"],
                    "draft_keywords": ["unregistered mixer"],
                    "regex": r"\bECCN\s+\d[A-E]\d{3}\b",
                }
            ]
        }
    )
    (tmp_path / "custom.json").write_text(payload, encoding="utf-8")
    rules = load_custom_rules(tmp_path)
    assert len(rules) == 1 and rules[0].rule_id == "POL-140"

    d_kw = decide(Evidence({"verdict": "answerable"}, [], ["Used tornado cash"], {"ok": True}, rules), "turbo")
    assert "POL-140" in d_kw.triggered_rules

    d_dkw = decide(
        Evidence({"verdict": "answerable"}, [], ["Clean note"], {"ok": True}, rules, draft="unregistered mixer [1]"),
        "turbo",
    )
    assert "POL-140" in d_dkw.triggered_rules

    d_rx = decide(Evidence({"verdict": "answerable"}, [], ["Shipped ECCN 3A001 parts"], {"ok": True}, rules), "turbo")
    assert "POL-140" in d_rx.triggered_rules

    d_clean = decide(Evidence({"verdict": "answerable"}, [], ["Acme opened an office"], {"ok": True}, rules), "turbo")
    assert "POL-140" not in d_clean.triggered_rules


def test_dynamic_rule_validation_rejects_bad_regex_and_bypass() -> None:
    with pytest.raises(PolicyError):
        parse_policy(json.dumps({"rules": [{"rule_id": "POL-141", "title": "Bad", "regex": "[unclosed"}]}))
    with pytest.raises(PolicyError):
        parse_policy(
            json.dumps(
                {"rules": [{"rule_id": "POL-142", "title": "Bypass", "keywords": ["x"], "turbo_bypass": True}]}
            )
        )
    with pytest.raises(PolicyError):
        parse_policy(json.dumps({"rules": [{"rule_id": "POL-006", "title": "Override", "keywords": ["x"]}]}))


def test_set_pack_enabled_persists_and_protects_core(tmp_path: Path) -> None:
    cfg = tmp_path / "packs.json"
    ps = set_pack_enabled("cyber_security", False, tenant="default", path=cfg)
    assert "cyber_security" not in ps["packs"]
    assert "cyber_security" not in pack_settings("default", cfg)["packs"]

    ps2 = set_pack_enabled("cyber_security", True, tenant="default", path=cfg)
    assert "cyber_security" in ps2["packs"]

    with pytest.raises(PolicyError):
        set_pack_enabled("core", False, tenant="default", path=cfg)
    with pytest.raises(PolicyError):
        set_pack_enabled("nonexistent_pack", True, tenant="default", path=cfg)


def test_set_pack_enabled_writes_lf_line_endings_on_every_platform(tmp_path: Path) -> None:
    cfg = tmp_path / "packs.json"
    set_pack_enabled("uk_smcr", True, path=cfg)
    assert b"\r" not in cfg.read_bytes()


def test_redirected_pack_config_file_is_the_one_written_and_read(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    real = governance.PACK_CONFIG_FILE.read_bytes()
    monkeypatch.setattr(governance, "PACK_CONFIG_FILE", tmp_path / "packs.json")
    set_pack_enabled("cyber_security", False)
    assert governance.PACK_CONFIG_FILE.exists()
    assert "cyber_security" not in pack_settings()["packs"]
    assert (governance.ROOT / "policies" / "packs.json").read_bytes() == real


def test_simulate_policies_returns_hits() -> None:
    res = simulate_policies(
        evidence_text="CloudHost hit by ransomware outage and filed Form 8-K Item 1.05.",
        draft="Answer: CloudHost hit by ransomware outage [1].",
    )
    assert res["execution_directive"] == "HALT_FOR_HUMAN_DECISION"
    assert {"POL-004", "POL-028", "POL-031"} <= set(res["decision"]["triggered_rules"])


def test_api_dynamic_policy_routes(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    monkeypatch.setattr(governance, "PACK_CONFIG_FILE", tmp_path / "packs.json")
    monkeypatch.setattr(harness, "CUSTOM_POLICY_DIR", tmp_path / "custom")
    monkeypatch.setattr(server, "CUSTOM_POLICY_DIR", tmp_path / "custom")
    monkeypatch.setattr(audit, "AUDIT_PATH", tmp_path / "audit.jsonl")
    monkeypatch.setitem(server.STATE, "store", Store(tmp_path / "state.db"))
    monkeypatch.setitem(server.STATE, "harness", None)

    client = TestClient(server.app)
    r0 = client.get("/api/policies")
    assert r0.status_code == 200
    body = r0.json()
    assert body["total_builtin"] == 50 and len(body["packs"]) == 17

    r_tog = client.post("/api/policies/packs/toggle", json={"pack_id": "uk_smcr", "enabled": True})
    assert r_tog.status_code == 200
    assert any(p["id"] == "uk_smcr" and p["enabled"] for p in r_tog.json()["packs"])

    r_rule = client.post(
        "/api/policies/rule",
        json={
            "rule_id": "POL-188",
            "title": "Sanctioned port transshipment",
            "severity": "HIGH",
            "framework": "OFAC Maritime",
            "citation": "Sanctions Advisory",
            "keywords": ["dark fleet"],
            "draft_keywords": [],
            "relations": [],
            "regex": "",
        },
    )
    assert r_rule.status_code == 200
    assert r_rule.json()["file"] == "rule_pol188.json"

    r_sim = client.post(
        "/api/policies/simulate",
        json={"evidence_text": "Vessel used dark fleet transfer.", "draft": "Answer: dark fleet transfer [1]."},
    )
    assert r_sim.status_code == 200
    assert "POL-188" in r_sim.json()["decision"]["triggered_rules"]

    r_del = client.delete("/api/policies/custom/rule_pol188.json")
    assert r_del.status_code == 200
    assert not (tmp_path / "custom" / "rule_pol188.json").exists()
