"""Integration: structural abstention (no LLM call), hub_only, numbered evidence, citation verification."""

from __future__ import annotations

import pytest
from selfgraph import entity_id

from provenant.dataset import NULL_ANSWER, Question
from provenant.generator import Generator, citation_report
from provenant.graph_store import open_graph
from provenant.llm import LLMClient
from provenant.retriever import Manifest, ProvenantConfig, ProvenantSystem
from provenant.systems import ContextItem
from tests.fixtures_graph import load_fixture

pytestmark = pytest.mark.hydradb


def _system(g, settings, tmp_path, **cfg):  # type: ignore[no-untyped-def]
    return ProvenantSystem(
        g,
        Generator(LLMClient(settings)),
        ProvenantConfig(**cfg),
        manifest=Manifest(tmp_path / f"manifest_{g.namespace}.json"),
    )


async def test_unknown_entities_abstain_without_any_llm_call(namespace, tmp_path, settings, stub_litellm) -> None:  # type: ignore[no-untyped-def]
    async with open_graph(namespace) as g:
        await load_fixture(g, tmp_path)
        pg = _system(g, settings, tmp_path)
        ans = await pg.answer(Question(qid="t1", query="Who founded Zephyrine Aeronautics in Oslo?"))
        assert ans.abstained and ans.answer == NULL_ANSWER
        assert ans.abstain_reason == "check_answerable:not_answerable"
        assert ans.usage.usd == 0 and stub_litellm["calls"] == 0


async def test_multihop_answer_has_passages_dates_and_valid_citations(
    namespace,
    tmp_path,
    settings,  # type: ignore[no-untyped-def]
    stub_litellm,
) -> None:
    async with open_graph(namespace) as g:
        await load_fixture(g, tmp_path)
        pg = _system(g, settings, tmp_path, strategy="bfs", depth=3)
        ans = await pg.answer(
            Question(qid="t2", query="Which company acquired the startup that Ari Stone founded?"), include_graph=True
        )
        assert not ans.abstained and stub_litellm["calls"] == 1
        kinds = {it.kind for it in ans.context}
        assert "passage" in kinds and "relation" in kinds
        passages = [it for it in ans.context if it.kind == "passage"]
        assert all(it.published_at and it.source and it.url for it in passages), "passages carry provenance"
        assert [it.n for it in ans.context] == list(range(1, len(ans.context) + 1))
        assert ans.citations["all_citations_resolve"] is True
        assert any(e["rel"] == "ACQUIRED" for e in ans.graph["edges"])  # type: ignore[index]
        rel_text = " ".join(it.text for it in ans.context if it.kind == "relation")
        assert "Nimbus Robotics -[ACQUIRED]-> Qubit Farms" in rel_text and "(as of 2023-06-10)" in rel_text


def test_fabricated_citation_is_flagged() -> None:
    items = [ContextItem(n=1, kind="passage", id="p1", text="Lee Park became chief executive of Nimbus Robotics.")]
    ok = citation_report("Lee Park leads Nimbus Robotics [1].", items, abstained=False)
    bad = citation_report("Lee Park leads Nimbus Robotics [7].", items, abstained=False)
    unsupported = citation_report("Dana Ortiz leads Nimbus Robotics [1].", items, abstained=False)
    none = citation_report("Lee Park leads Nimbus Robotics.", items, abstained=False)
    assert ok["all_citations_resolve"] and ok["ok"]
    assert not bad["all_citations_resolve"] and bad["unknown"] == [7]
    assert unsupported["all_citations_resolve"] and not unsupported["ok"]  # number exists, claim not in record
    assert not none["all_citations_resolve"], "an answer with no citation does not count as verified"


async def test_hub_only_connection_is_uncertain(namespace, tmp_path) -> None:  # type: ignore[no-untyped-def]
    async with open_graph(namespace) as g:
        ents = [
            {"type": "Organization", "name": "Megacorp Holdings"},
            {"type": "Person", "name": "Ivo Left"},
            {"type": "Person", "name": "Uma Right"},
        ]
        hub = entity_id("Organization", "Megacorp Holdings")  # suffixes like "Holdings" are dropped from ids
        rels = [
            {"from_entity": "person:ivo-left", "type": "WORKS_FOR", "to_entity": hub},
            {"from_entity": "person:uma-right", "type": "WORKS_FOR", "to_entity": hub},
        ]
        for i in range(52):
            ents.append({"type": "Person", "name": f"Staff Member {i:02d}"})
            rels.append({"from_entity": f"person:staff-member-{i:02d}", "type": "WORKS_FOR", "to_entity": hub})
        await g.insert.facts({"entities": ents, "relations": rels}, source_id="hub")
        rep = await g.check_answerable("Ivo Left Uma Right", terms=["Ivo Left", "Uma Right"])
        assert rep.verdict == "uncertain" and rep.hub_only
        r = await g.retrieve("Ivo Left and Uma Right", skip_hubs=True, depth=3)
        assert hub in r.hubs
