"""Events A (citation repair), B (challenger revision), C (human disposition) emit valid TRL DPO records."""

import json

import pytest

from provenant import audit, preference_logger
from provenant.cascade import T0, T1, T2, T3, commit_tier
from provenant.prompt_contract import STATIC_PREFIX, STATIC_PREFIX_SHA256, build_packet


@pytest.fixture()
def pairs(tmp_path, monkeypatch):
    path = tmp_path / "pairs.jsonl"
    monkeypatch.setattr(preference_logger, "PATH", path)
    monkeypatch.setattr(audit, "AUDIT_PATH", tmp_path / "audit.jsonl")
    return path


def _audit_hash() -> str:
    return audit.append("test.event", "tester", {"x": 1})["record_hash"]


@pytest.mark.parametrize("event", preference_logger.EVENTS)
def test_each_event_writes_valid_dpo_record(pairs, event):
    h = _audit_hash()
    rec = preference_logger.log_pair(event, "P", "good [1]", "bad [9]", h, ["POL-005"])
    assert rec is not None
    got, bad = preference_logger.read_pairs(pairs)
    assert bad == 0 and len(got) == 1
    r = got[0]
    assert {"prompt", "chosen", "rejected"} <= set(r) and r["source_event"] == event
    assert r["audit_record_hash"] == h and audit.verify()["ok"]


def test_secrets_and_pii_are_stripped(pairs):
    preference_logger.log_pair("citation_repair", "key gsk_abcdefghijk mail a.b@corp.com", "ok [1]", "no", "h")
    text = pairs.read_text(encoding="utf-8")
    assert "gsk_abcdefghijk" not in text and "a.b@corp.com" not in text and "[REDACTED]" in text


def test_identical_pair_is_not_a_preference(pairs):
    assert preference_logger.log_pair("citation_repair", "p", "same", "same", "h") is None


def test_split_is_deterministic_and_dedupes(pairs):
    for i in range(30):
        preference_logger.log_pair("human_disposition", f"p{i}", "c", "r", "h")
    preference_logger.log_pair("human_disposition", "p0", "c", "r", "h")  # duplicate
    recs, _ = preference_logger.read_pairs(pairs)
    a, b = preference_logger.split(recs), preference_logger.split(recs)
    assert a == b and len(a[0]) + len(a[1]) == 30


def test_static_prefix_is_byte_identical():
    p1, p2 = build_packet(["Records: x", "Question: a"]), build_packet(["Records: y", "Question: b"])
    assert p1.startswith(STATIC_PREFIX) and p2.startswith(STATIC_PREFIX)
    assert json.dumps(STATIC_PREFIX_SHA256)  # stable hash exported for cache telemetry


def test_compute_tiers():
    assert commit_tier({"action": "ABSTAIN"}, 0, 0) == T0
    assert commit_tier({"action": "AUTO_CLEARED", "risk_tier": "LOW"}, 0, 0) == T1
    assert commit_tier({"action": "HUMAN_APPROVAL_REQUIRED", "risk_tier": "HIGH"}, 0, 0) == T2
    assert commit_tier({"action": "HUMAN_APPROVAL_REQUIRED", "risk_tier": "HIGH"}, 0, 1) == T3
