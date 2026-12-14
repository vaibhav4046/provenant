"""Watchlist sweep diff logic (no HydraDB): only NEW findings are reported; a re-run reports nothing."""

from __future__ import annotations

from scripts.watchlist_sweep import diff, failed_closed, findings_for, read_watchlist

TRIAGE = {
    "status": "HUMAN_APPROVAL_REQUIRED",
    "triggered_rules": ["POL-001"],
    "risk_tier": "CRITICAL",
    "bundle_id": "bnd_1",
    "temporal_alerts": ["CEO_OF Acme: Bob (2023) -> Ann (2024)"],
}
SCREEN = {
    "matches": [
        {
            "entity_id": "NK-1",
            "name": "Acme Ltd",
            "score": 1.0,
            "strong_match": True,
            "lists": ["US OFAC SDN"],
            "why": "exact",
        },
        {"entity_id": "NK-2", "name": "Acme Oil", "score": 0.5, "strong_match": False, "lists": []},
    ]
}


def test_findings_cover_rules_superseded_and_strong_sanctions_only() -> None:
    f = findings_for("Acme", TRIAGE, SCREEN)
    assert [x["kind"] for x in f] == ["graph_adverse_rule", "superseded_fact", "sanctions_match"]
    assert f[2]["tier"] == "CRITICAL" and "US OFAC SDN" in f[2]["detail"]


def test_auto_cleared_name_has_no_findings() -> None:
    assert findings_for("Quiet Co", {"status": "AUTO_CLEARED_ZERO_TOKEN", "triggered_rules": []}, {"matches": []}) == []


def test_first_run_everything_new_second_run_nothing_new() -> None:
    cur = findings_for("Acme", TRIAGE, SCREEN)
    assert len(diff([], cur)["new"]) == 3
    again = diff(cur, findings_for("Acme", TRIAGE, SCREEN))
    assert again == {"new": [], "resolved": []}


def test_new_rule_is_new_and_dropped_rule_is_resolved() -> None:
    prev = findings_for("Acme", TRIAGE, None)
    cur = findings_for("Acme", {**TRIAGE, "triggered_rules": ["POL-002"], "temporal_alerts": []}, None)
    d = diff(prev, cur)
    assert [x["detail"] for x in d["new"]] == ["POL-002"]
    assert {x["kind"] for x in d["resolved"]} == {"graph_adverse_rule", "superseded_fact"}


def test_read_watchlist_skips_comments_blanks_and_duplicates(tmp_path) -> None:  # type: ignore[no-untyped-def]
    p = tmp_path / "w.txt"
    p.write_text("# header\nApple\n\nApple  # dup\nFTX\n", encoding="utf-8")
    assert read_watchlist(p) == ["Apple", "FTX"]


def test_pol006_alone_is_a_failed_check_not_a_finding() -> None:
    assert failed_closed({"status": "HUMAN_APPROVAL_REQUIRED", "triggered_rules": ["POL-006"]})
    assert not failed_closed(TRIAGE) and not failed_closed(None)
