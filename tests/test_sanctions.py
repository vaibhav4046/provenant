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
from provenant.sanctions.service import Screener, new_since, read_text, safe_cell, screen_csv, verify_log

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


# Each case below is an input that an independent review showed to return NO MATCH for a listed party.
@pytest.mark.parametrize(
    ("query", "ref"),
    [
        ("Ramzan Kadyrov", "RUS0109"),  # the list has a middle name
        ("Viktor Bout", "8279"),
        ("Elvira Nabiullina", "RUS1649"),
        ("Ali Khamenei", "26945"),
        ("Kadyrov Ramzan", "RUS0109"),
        ("President Vladimir Putin", "RUS0251"),  # a title in front or behind
        ("Sir Vladimir Putin", "RUS0251"),
        ("Vladimir Putin, President", "RUS0251"),
        ("General Qasem Soleimani", "INU0398"),
        ("KGK Ltd", "4702"),  # a three letter name with a legal form
        ("KGK LLC", "4702"),
        ("OOO KGK", "4702"),
        ("Sobol L.L.C.", "RUS0195"),  # dots inside the legal form
        ("MV PARISAN", "25384"),  # a ship written with its prefix
        ("M/V Parisan", "25384"),
        ("MT PARISAN", "25384"),
    ],
)
def test_a_listed_party_is_found_as_people_write_it(screener: Screener, query: str, ref: str) -> None:
    result = screener.screen(query)
    assert result.verdict in ("STRONG MATCH", "POSSIBLE MATCH"), query
    assert ref in {m.ref for m in result.matches}


@pytest.mark.parametrize(
    ("number", "ref"),
    [
        ("IMO No. 9826902", "51771"),
        ("IMO number: 9826902", "51771"),
        ("9826902.0", "51771"),  # a spreadsheet turned the number into 9826902.0
        ("01074897", "906"),  # company number
        ("HRB96201", "15675"),  # commercial registry
        ("RA-76842", "40182"),  # aircraft tail number
    ],
)
def test_a_number_is_found_however_it_is_typed(screener: Screener, number: str, ref: str) -> None:
    result = screener.screen("Unrelated Name Holdings", number=number)
    assert result.verdict == "STRONG MATCH" and ref in {m.ref for m in result.matches}


@pytest.mark.parametrize("query", ["????", "-", "123", "\u91d1\u6b63\u6069"])
def test_input_that_cannot_be_checked_is_not_called_no_match(screener: Screener, query: str) -> None:
    result = screener.screen(query)
    assert result.verdict == "NOT CHECKED" and result.warnings


def test_a_number_that_is_too_short_and_an_unknown_type_are_said_out_loud(screener: Screener) -> None:
    result = screener.screen("Sberbank", number="12", kind="Company")
    assert result.verdict == "STRONG MATCH"  # "Company" means organisation: it does not weaken the match
    assert any("number" in w for w in result.warnings)
    assert any("type" in w for w in screener.screen("Sberbank", kind="banana").warnings)


def test_old_or_empty_lists_are_refused_or_flagged(tmp_path: Path, screener: Screener) -> None:
    empty = tmp_path / "empty.jsonl.gz"
    none = {"sha256": "a" * 64, "entries": 0}
    lists.write_snapshot(empty, [], {"UK": none, "US": none})
    with pytest.raises(ValueError, match="no entries"):
        Screener(empty, tmp_path / "a.jsonl")
    old = tmp_path / "old.jsonl.gz"
    versions = {k: v | {"fetched_at": "2019-01-01T00:00:00+00:00"} for k, v in screener.versions.items()}
    lists.write_snapshot(old, screener.index.entries, versions)
    result = Screener(old, tmp_path / "b.jsonl").screen("Granville Road Management Company Ltd")
    assert result.verdict == "NO MATCH" and any("days old" in w for w in result.warnings)


def test_a_download_that_shrank_is_not_accepted() -> None:
    lists.check_counts({"UK": 6478, "US": 19635}, {"UK": 6478, "US": 19635})
    with pytest.raises(ValueError, match="UK"):
        lists.check_counts({"UK": 1648, "US": 19635}, None)
    with pytest.raises(ValueError, match="US"):
        lists.check_counts({"UK": 6478, "US": 16000}, {"UK": 6478, "US": 19635})


@pytest.mark.parametrize(
    "text",
    [
        'name\n"Acme Widgets\nVladimir Putin\nSberbank\n',  # a stray quote swallows the rows below
        "name\nZaydan, Muhammad\n",  # a comma that is not quoted cuts the name
        'name\n"two\nlines"\n',
    ],
)
def test_a_broken_file_is_refused_not_half_checked(screener: Screener, text: str) -> None:
    with pytest.raises(ValueError):
        screen_csv(screener, text)


def test_semicolon_files_and_spreadsheet_encodings_are_read(screener: Screener, tmp_path: Path) -> None:
    out, counts = screen_csv(screener, "name;type\nSberbank;organisation\n")
    assert counts["STRONG MATCH"] == 1
    for encoding in ("cp1252", "utf-16", "utf-8-sig"):
        path = tmp_path / f"{encoding}.csv"
        path.write_text("name\nSoci\u00e9t\u00e9 Sberbank\n", encoding=encoding)
        assert "Soci\u00e9t\u00e9" in read_text(path)


def test_a_second_listing_of_the_same_name_is_new(screener: Screener) -> None:
    before, _ = screen_csv(screener, "name\nAlexander Sobol\n")
    refs = next(csv.DictReader(io.StringIO(before)))["all_refs"]
    assert refs
    after = before.replace(refs, refs + "|US:999999")
    assert [r["name"] for r in new_since(before, after)] == ["Alexander Sobol"]


def test_the_log_must_still_hold_every_timestamped_record(screener: Screener) -> None:
    for name in ("Sberbank", "KGK", "Sobol"):
        screener.screen(name)
    anchors = screener.audit_path.parent / "anchors"
    anchors.mkdir()
    head = audit.verify(screener.audit_path)["head"]
    (anchors / f"audit-head-3-{head[:12]}.txt").write_text(head + "\n", encoding="utf-8")
    assert verify_log(screener.audit_path)["ok"]
    first = screener.audit_path.read_text(encoding="utf-8").split("\n")[0]
    screener.audit_path.write_text(first + "\n", encoding="utf-8")
    assert verify_log(screener.audit_path)["ok"] is False
    screener.audit_path.unlink()
    assert verify_log(screener.audit_path)["ok"] is False


def test_bad_input_to_the_api_is_a_message_and_not_a_crash(screener: Screener) -> None:
    with TestClient(create_app(screener), raise_server_exceptions=False) as client:
        bad = client.post("/api/screen", content=b'{"name":"\\ud800"}', headers={"content-type": "application/json"})
        assert bad.status_code == 422
        long = client.post("/api/batch", json={"csv": "name\n" + "x" * 140_000})
        assert long.status_code == 422
