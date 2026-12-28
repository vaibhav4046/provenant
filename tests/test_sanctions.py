"""Screening, on real records from the official lists (tests/fixtures/sanctions). No network."""

from __future__ import annotations

import csv
import io
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from provenant import audit
from provenant.sanctions import lists
from provenant.sanctions.api import create_app
from provenant.sanctions.match import core, forms, normalise
from provenant.sanctions.service import Screener, new_since, safe_cell, screen_csv

FIXTURES = Path(__file__).with_name("fixtures") / "sanctions"


@pytest.fixture
def screener(tmp_path: Path) -> Screener:
    uk = lists.parse_uk((FIXTURES / "uk-excerpt.csv").read_text(encoding="utf-8"))
    us = lists.parse_ofac((FIXTURES / "ofac-excerpt.xml").read_text(encoding="utf-8"))
    snapshot = tmp_path / "lists.jsonl.gz"
    versions = {"UK": {"sha256": "a" * 64, "entries": len(uk)}, "US": {"sha256": "b" * 64, "entries": len(us)}}
    lists.write_snapshot(snapshot, uk + us, versions)
    return Screener(snapshot, tmp_path / "audit.jsonl")


def test_both_lists_are_read_with_aliases_birth_years_and_numbers(screener: Screener) -> None:
    by_ref = {e.ref: e for e in screener.index.entries}
    abbas = by_ref["2674"]
    assert abbas.primary == "Abu ABBAS" and ("Muhammad ZAYDAN", "alias") in abbas.names
    assert abbas.birth_years == (1948,) and abbas.kind == "person"
    assert by_ref["RUS2176"].kind == "ship" and by_ref["RUS2176"].identifiers
    assert by_ref["RUS0256"].source == "UK" and by_ref["RUS0256"].programme.startswith("The Russia")


def test_a_snapshot_reads_back_the_same_entries(screener: Screener, tmp_path: Path) -> None:
    again = tmp_path / "again.jsonl.gz"
    lists.write_snapshot(again, screener.index.entries, screener.versions)
    assert lists.read_snapshot(again) == (screener.index.entries, screener.versions)


@pytest.mark.parametrize(
    ("query", "ref"),
    [
        ("Muhamad Zaidan", "2674"),  # another transliteration
        ("ZAYDAN, Muhammad", "2674"),  # word order
        ("Sberbank PJSC", "RUS0256"),  # a legal form more or less
    ],
)
def test_a_differently_written_name_is_found(screener: Screener, query: str, ref: str) -> None:
    result = screener.screen(query)
    assert result.verdict != "NO MATCH" and result.matches[0].ref == ref


def test_an_unrelated_company_is_not_flagged(screener: Screener) -> None:
    assert screener.screen("Granville Road Management Company Ltd").verdict == "NO MATCH"


def test_a_renamed_ship_is_found_by_number_and_not_by_name(screener: Screener) -> None:
    us_ship = next(e for e in screener.index.entries if e.ref == "51771")
    uk_ship = next(e for e in screener.index.entries if e.ref == "RUS2176")
    number = sorted(set(us_ship.identifiers) & set(uk_ship.identifiers))[0]
    assert normalise(us_ship.primary) != normalise(uk_ship.primary)
    by_name = {m.ref for m in screener.screen(uk_ship.primary).matches}
    assert "51771" not in by_name
    for typed in (number, f"IMO {number}", "IMO9826902", "9826902"):  # as a user would type it
        by_number = screener.screen(uk_ship.primary, number=typed)
        assert by_number.verdict == "STRONG MATCH" and {"51771", "RUS2176"} <= {m.ref for m in by_number.matches}


def test_a_different_birth_year_keeps_the_match_but_not_as_strong(screener: Screener) -> None:
    assert screener.screen("Muhammad Zaydan", birth_year=1948).verdict == "STRONG MATCH"
    doubt = screener.screen("Muhammad Zaydan", birth_year=1990)
    assert doubt.verdict == "POSSIBLE MATCH"
    assert any("year of birth differs" in r for r in doubt.matches[0].reasons)


def test_core_drops_filler_words_and_joins_particles() -> None:
    assert core("Joint-stock company 'Surgutinvestneft'") == "surgutinvestneft"
    assert core("Mohammed AL ZAHRANI") == "mohammed alzahrani"
    assert "sgm most" in forms("Stroygazmontazh-Most OOO (SGM-MOST OOO)")


def test_every_check_and_decision_is_in_a_chain_that_shows_changes(screener: Screener) -> None:
    result = screener.screen("Sberbank", actor="test")
    screener.decide(result.record, "different_entity", "A Person", "A different company with this name.")
    assert audit.verify(screener.audit_path)["records"] == 2
    with pytest.raises(ValueError, match="no check"):
        screener.decide("0" * 64, "same_entity", "A Person", "there is no such record")
    with pytest.raises(ValueError, match="reason"):
        screener.decide(result.record, "same_entity", "A Person", "short")
    text = screener.audit_path.read_text(encoding="utf-8").replace("Sberbank", "Sberbonk", 1)
    screener.audit_path.write_text(text, encoding="utf-8")
    assert audit.verify(screener.audit_path)["ok"] is False


def test_a_file_is_screened_and_a_formula_cannot_run(screener: Screener) -> None:
    text = 'name,type,country\nSberbank,organisation,\n=HYPERLINK("x"),,\n,,\n'
    out, counts = screen_csv(screener, text)
    rows = list(csv.DictReader(io.StringIO(out)))
    assert counts["STRONG MATCH"] == 1 and counts["skipped"] == 1
    assert rows[0]["list_ref"] == "RUS0256" and rows[1]["name"].startswith("'=")
    assert safe_cell("+1") == "'+1" and safe_cell("Acme") == "Acme"
    with pytest.raises(ValueError, match="column called name"):
        screen_csv(screener, "company\nx\n")


def test_only_new_or_changed_matches_are_reported(screener: Screener) -> None:
    before, _ = screen_csv(screener, "name\nGranville Road Management Company Ltd\nSberbank\n")
    assert new_since(before, before) == []
    after = before.replace("RUS0256", "RUS9999")
    assert [r["name"] for r in new_since(before, after)] == ["Sberbank"]


def test_the_api_answers_only_local_json_requests(screener: Screener) -> None:
    with TestClient(create_app(screener)) as client:
        assert "Sanctions check" in client.get("/").text
        reply = client.post("/api/screen", json={"name": "Sberbank"}).json()
        assert reply["verdict"] == "STRONG MATCH" and len(reply["record"]) == 64
        saved = client.post(
            "/api/decision",
            json={"record": reply["record"], "decision": "same_entity", "reviewer": "A", "reason": "same registration"},
        )
        assert saved.status_code == 200 and client.get("/api/audit").json()["records"] == 2
        assert client.post("/api/screen", data={"name": "x"}).status_code == 415  # a form from another site
        assert client.get("/api/status", headers={"host": "evil.example"}).status_code == 400
        assert client.post("/api/screen", json={"name": ""}).status_code == 422


async def test_an_agent_can_ask_but_cannot_decide(screener: Screener) -> None:
    from provenant.sanctions.mcp import build_server

    server = build_server(screener)
    assert {t.name for t in await server.list_tools()} == {"screen_name", "list_versions"}  # no decide tool
