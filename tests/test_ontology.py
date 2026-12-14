"""Ontology layer: FIBO table well-formed and complete, human-only actions, Entity 360 merge + lineage, JSON-LD.
No HydraDB, no LLM key: the graph is a fake Reader."""

from __future__ import annotations

import asyncio
import json
from typing import Any
from urllib.parse import urlparse

import pytest

from provenant import audit, harness
from provenant.harness import Harness, HarnessError
from provenant.ontology import entity_card, fibo, to_jsonld
from provenant.ontology.model import ACTION_TYPES, apply_action, describe, validate_action
from provenant.schema import ENTITY_TYPES, RELATION_TYPES
from provenant.store import DISPOSITIONS, Store
from tests.fakes import FakeSystem

EDGES = [
    # CEO_OF: old CEO retired, new CEO current (functional on the org side)
    {
        "src": "per:old",
        "rel": "CEO_OF",
        "dst": "org:acme",
        "current": False,
        "event_time": "2023-09-01",
        "revision": 2,
        "rid": "relation:r3",
    },
    {
        "src": "per:old",
        "rel": "CEO_OF",
        "dst": "org:acme",
        "current": True,
        "event_time": "2023-09-01",
        "revision": 1,
        "rid": "relation:r3",
    },
    {
        "src": "per:new",
        "rel": "CEO_OF",
        "dst": "org:acme",
        "current": True,
        "event_time": "2023-12-01",
        "revision": 1,
        "rid": "relation:r4",
    },
    {
        "src": "org:regulator",
        "rel": "SUED",
        "dst": "org:acme",
        "current": True,
        "event_time": "2023-11-02",
        "revision": 1,
        "rid": "relation:r2",
    },
    {
        "src": "org:holdco",
        "rel": "OWNS",
        "dst": "org:acme",
        "current": True,
        "event_time": "2022-01-01",
        "revision": 1,
        "rid": "relation:r5",
    },
    {
        "src": "pub:x",
        "rel": "MENTIONS",
        "dst": "org:acme",
        "current": True,
        "event_time": None,
        "revision": 1,
        "rid": "relation:r9",
    },
]
UP = {  # owners above holdco: two more hops, then a fourth hop that must NOT be followed
    "org:holdco": [
        {
            "src": "org:topco",
            "rel": "OWNS",
            "dst": "org:holdco",
            "current": True,
            "revision": 1,
            "event_time": "2021-01-01",
            "rid": "relation:r6",
        }
    ],
    "org:topco": [
        {
            "src": "per:ubo",
            "rel": "CONTROLS",
            "dst": "org:topco",
            "current": True,
            "revision": 1,
            "event_time": "2020-01-01",
            "rid": "relation:r7",
        }
    ],
    "per:ubo": [
        {"src": "org:hidden", "rel": "OWNS", "dst": "per:ubo", "current": True, "revision": 1, "rid": "relation:r8"}
    ],
}
ARTICLES = {
    f"doc-{i}": {
        "title": f"Story {i}",
        "url": f"https://news.example/{i}",
        "published_at": "2023-12-01",
        "source": "Example News",
    }
    for i in range(10)
}


class FakeReader:
    def __init__(self) -> None:
        self.edge_calls = 0

    async def find(self, name: str) -> dict[str, Any] | None:
        if name.lower() not in {"acme", "acme corp"}:
            return None
        return {"id": "org:acme", "name": "Acme Corp", "type": "Organization", "aliases": ["Acme"]}

    async def edges(self, ids: list[str]) -> list[dict[str, Any]]:
        self.edge_calls += 1
        return EDGES if ids == ["org:acme"] else [e for i in ids for e in UP.get(i, [])]

    async def names(self, ids: list[str]) -> dict[str, dict[str, Any]]:
        return {i: {"name": i.split(":")[1].title(), "type": "Organization"} for i in ids}

    async def evidence(self, rids: list[str]) -> dict[str, list[dict[str, Any]]]:
        return {
            r: [{"target_id": r, "source_id": f"doc-{r[-1]}", "source_version": "sv:1", "quote": "q"}] for r in rids
        }


async def no_hit(name: str) -> dict[str, Any]:
    return {"query": name, "strong_match": False, "matches": []}


def card(store: Store | None = None) -> dict[str, Any]:
    return asyncio.run(entity_card("Acme", FakeReader(), ARTICLES, store, no_hit))


# --- FIBO table -----------------------------------------------------------------------------------------------


def _all_terms() -> list[fibo.Term]:
    return [*fibo.ENTITY_TYPES.values(), *fibo.RELATIONS.values(), *fibo.CLASSES.values()]


def test_fibo_iris_are_well_formed_and_verified_ones_come_from_fibo() -> None:
    for t in _all_terms():
        for iri in (t.iri, t.fallback, t.verified_in):
            if iri:
                u = urlparse(iri)
                assert u.scheme in ("https", "http") and u.netloc and " " not in iri, iri
        assert t.verified == (t.iri is not None)
        if t.verified:
            assert t.verified_in and t.verified_in.startswith("https://spec.edmcouncil.org/fibo/ontology/")
            assert t.iri.startswith(("https://spec.edmcouncil.org/fibo/ontology/", "https://www.omg.org/spec/Commons/"))
            assert t.iri.endswith(t.label)
        else:
            assert t.note, "an unmapped term must say why"


def test_every_schema_type_and_relation_is_mapped_or_explicitly_unmapped() -> None:
    assert {t["name"] for t in ENTITY_TYPES} == set(fibo.ENTITY_TYPES)
    assert {r["type"] for r in RELATION_TYPES} <= set(fibo.RELATIONS)
    assert len(RELATION_TYPES) == 23
    cov = fibo.table()["coverage"]
    assert 0 < cov["mapped"] < cov["total"]


# --- action types ---------------------------------------------------------------------------------------------


@pytest.fixture
def h(tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(audit, "AUDIT_PATH", tmp_path / "audit.jsonl")
    monkeypatch.setattr(harness, "CUSTOM_POLICY_DIR", tmp_path / "custom")
    return Harness(FakeSystem(), store=Store(tmp_path / "state.db"))  # type: ignore[arg-type]


def test_action_types_map_onto_existing_dispositions() -> None:
    assert {a.disposition for a in ACTION_TYPES} <= set(DISPOSITIONS)
    assert all("never an AI host" in a.permission for a in ACTION_TYPES)
    assert {a["name"] for a in describe()["action_types"]} == {
        "approve_release",
        "escalate",
        "keep_watching",
        "close_false_alarm",
        "reject",
    }


@pytest.mark.parametrize(
    "reviewer,reason,confirmed,msg",
    [
        ("claude-host", "checked the filings in full", True, "human reviewer"),
        ("Codex agent", "checked the filings in full", True, "human reviewer"),
        ("Jane Doe", "", True, "reason"),
        ("Jane Doe", "too short", True, "reason"),
        ("Jane Doe", "checked the filings in full", False, "human_confirmed"),
    ],
)
def test_action_rejects_ai_reviewer_and_missing_reason(reviewer: str, reason: str, confirmed: bool, msg: str) -> None:
    with pytest.raises(HarnessError, match=msg):
        validate_action("escalate", "TKT-1", reviewer, reason, confirmed)


def test_action_writes_through_record_disposition(h: Harness) -> None:
    tid = h.store.open_ticket(None, "HIGH", ["POL-001"], "L1 alert: Acme Corp", {})
    with pytest.raises(HarnessError):
        apply_action(h, "escalate", tid, "gpt-reviewer", "looked at it carefully")
    out = apply_action(h, "escalate", tid, "Jane Doe", "lawsuit confirmed in two filings", human_confirmed=True)
    assert out["disposition"] == "ESCALATE_REGULATORY_LEGAL" and out["audit_record_hash"]
    c = card(h.store)
    assert c["decisions"][0]["id"] == tid and c["decisions"][0]["audit_record_hash"] == out["audit_record_hash"]


# --- entity 360 -----------------------------------------------------------------------------------------------


def test_card_merges_current_vs_superseded() -> None:
    c = card()
    assert c["found"] and c["canonical_name"] == "Acme Corp" and c["aliases"] == ["Acme"]
    assert c["fibo_type"]["iri"] == fibo.CLASSES["LegalEntity"].iri
    cur = {f["relation_id"] for f in c["facts"]["current"]}
    sup = c["facts"]["superseded"]
    assert cur == {"relation:r4", "relation:r2", "relation:r5"}  # MENTIONS is provenance, not a fact
    assert [f["relation_id"] for f in sup] == ["relation:r3"]  # highest revision (retired) wins
    assert sup[0]["superseded_by"] == "relation:r4"
    assert [o["other"]["id"] for o in c["officers"] if o["current"]] == ["per:new"]
    assert "POL-001" in c["adverse_events"]["triggered_rules"]  # SUED on the entity
    assert c["sanctions"]["status"] == "checked"


def test_ownership_chain_stops_at_three_hops() -> None:
    chain = card()["ownership_chain"]
    assert [(x["hop"], x["owner"]["id"]) for x in chain] == [(1, "org:holdco"), (2, "org:topco"), (3, "per:ubo")]
    assert all(x["lineage"] for x in chain)


def test_lineage_present_for_every_fact() -> None:
    c = card()
    facts = c["facts"]["current"] + c["facts"]["superseded"]
    assert facts and c["lineage_complete"]
    for f in facts:
        assert f["lineage"][0]["url"].startswith("https://news.example/") and f["lineage"][0]["title"]


def test_unknown_entity_and_bad_name() -> None:
    assert asyncio.run(entity_card("Nobody Ltd", FakeReader()))["found"] is False
    with pytest.raises(ValueError):
        asyncio.run(entity_card("   ", FakeReader()))


# --- JSON-LD --------------------------------------------------------------------------------------------------


def test_jsonld_export_has_context_and_fibo_iris() -> None:
    doc = json.loads(json.dumps(to_jsonld(card())))
    assert doc["@context"]["fibo-fnd-oac-own"].startswith("https://spec.edmcouncil.org/fibo/")
    blob = json.dumps(doc)
    assert fibo.RELATIONS["OWNS"].iri in blob and fibo.RELATIONS["CEO_OF"].iri in blob
    stmts = [n for n in doc["@graph"] if n.get("@type") == fibo.PREFIXES["rdf"] + "Statement"]
    assert len(stmts) == 4 and all(s[fibo.PREFIXES["prov"] + "wasDerivedFrom"] for s in stmts)
    assert all(n["@id"].startswith(("urn:provenant:", "https://")) for n in doc["@graph"])
