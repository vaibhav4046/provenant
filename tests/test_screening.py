"""Sanctions screening: pure scoring/normalisation (no HydraDB) + one live seek against namespace `sanctions`."""

from __future__ import annotations

import pytest

from provenant import screening as sc


def test_normalise_strips_accents_case_and_punctuation() -> None:
    assert sc.normalise("  Société  Générale, S.A. ") == "societe generale s a"
    assert sc.normalise("AL-QAIDA") == "al qaida"


def test_tokens_drop_legal_forms_and_single_letters() -> None:
    assert sc.tokens("Rosneft Oil Company PJSC") == {"rosneft", "oil"}
    assert sc.tokens("J. Smith Ltd") == {"smith"}


def test_exact_alias_hit_scores_one_and_says_alias() -> None:
    s, matched, why = sc.score_names("vladimir putin", "Vladimir Vladimirovich PUTIN", ["Vladimir Putin", "Путин"])
    assert s == 1.0 and matched == "Vladimir Putin" and "exact alias hit" in why


def test_token_overlap_is_jaccard_and_order_free() -> None:
    assert sc.score_names("Putin Vladimir", "Vladimir Putin", [])[0] == 1.0
    assert sc.score_names("Putin", "Vladimir Putin", [])[0] == 0.5
    assert sc.score_names("Acme Widgets", "Globex Oil", [])[0] == 0.0


def test_rank_orders_by_score_flags_strong_and_cites_lists() -> None:
    rows = [
        {"sid": "a", "name": "Ivan Petrov", "aliases": "", "datasets": "EU FSF;UK HMT", "programs": "EU-UKR"},
        {"sid": "b", "name": "Ivan Petrovich Sidorov", "aliases": "Ivan Sidorov", "datasets": "US OFAC SDN"},
        {"sid": "c", "name": "Unrelated Shipping", "aliases": "", "datasets": "X"},
    ]
    out = sc.rank("Ivan Petrov", rows)
    assert [m["entity_id"] for m in out] == ["a", "b"]  # c scores 0 and is dropped
    assert out[0]["strong_match"] is True and out[0]["lists"] == ["EU FSF", "UK HMT"]
    assert out[1]["strong_match"] is False and out[1]["score"] < sc.STRONG_MATCH_SCORE


def test_schema_filter_skips_vessels_sharing_a_name() -> None:
    rows = [
        {"sid": "v", "name": "ADYGEYA", "aliases": "AMAZON", "schema": "Vessel"},
        {"sid": "c", "name": "Amazon Trading", "aliases": "", "schema": "Company"},
    ]
    assert [m["entity_id"] for m in sc.rank("Amazon", rows)] == ["v", "c"]
    assert [m["entity_id"] for m in sc.rank("Amazon", rows, schemas=sc.PARTY_SCHEMAS)] == ["c"]


def test_node_ids_are_namespaced() -> None:
    assert sc.node_id("sanctions", "x") != sc.node_id("proofgraph", "x")


async def test_screen_rejects_empty_name() -> None:
    with pytest.raises(ValueError):
        await sc.screen("  Ltd. ")


@pytest.mark.hydradb
async def test_live_screen_finds_a_listed_entity() -> None:
    if not await sc.loaded_count():
        pytest.skip("sanctions namespace not loaded (make load-sanctions)")
    out = await sc.screen("Myanmar Yatai International Holding Group")
    assert out["strong_match"] and out["matches"][0]["lists"]
