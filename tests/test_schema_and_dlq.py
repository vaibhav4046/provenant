from __future__ import annotations

import json
from typing import Any

import pytest
from pydantic import ValidationError

from provenant.extraction import (
    ArticleExtraction,
    ExtractedEntity,
    ExtractedRelation,
    ExtractionCache,
    LLMExtractor,
    extract_all,
)
from provenant.ingestion import build_facts
from provenant.llm import LLMClient
from provenant.schema import FUNCTIONAL_RELATIONS, build_schema, canonical_type
from tests.conftest import make_article

GOOD = {
    "entities": [{"name": "Nimbus Robotics", "type": "Company"}, {"name": "Dana Ortiz", "type": "Person"}],
    "relations": [
        {
            "source": "Dana Ortiz",
            "relation": "ceo of",
            "target": "Nimbus Robotics",
            "quote": "Dana Ortiz, chief executive of Nimbus Robotics",
        }
    ],
}


def test_schema_builds_and_aliases_map() -> None:
    build_schema()
    assert canonical_type("Company") == "Organization"
    assert canonical_type("GPE") == "Location"
    assert canonical_type("Spaceship") is None
    assert {"CEO_OF", "PLAYS_FOR", "PUBLISHED"} <= set(FUNCTIONAL_RELATIONS)


def test_extraction_normalises_types_and_relations() -> None:
    ext = ArticleExtraction.model_validate(GOOD)
    assert ext.entities[0].type == "Organization"
    assert ext.relations[0].relation == "CEO_OF"


@pytest.mark.parametrize(
    "bad",
    [
        {"entities": [{"name": "", "type": "Person"}]},
        {"entities": [{"name": "X", "type": "Spaceship"}]},
        {"entities": [{"name": "X", "type": "Person", "extra": 1}]},
        {
            "entities": [{"name": "A", "type": "Person"}],
            "relations": [{"source": "A", "relation": "CEO_OF", "target": "Ghost", "quote": "q"}],
        },
        {"entities": [], "relations": [{"source": "A", "relation": "TELEPORTED", "target": "B", "quote": "q"}]},
    ],
)
def test_malformed_extractions_rejected_structurally(bad: dict[str, Any]) -> None:
    with pytest.raises(ValidationError):
        ArticleExtraction.model_validate(bad)


async def test_llm_retry_with_schema_feedback_then_success(settings, stub_litellm, tmp_path) -> None:  # type: ignore[no-untyped-def]
    stub_litellm["script"] = ["not json at all", json.dumps(GOOD)]
    ex = LLMExtractor(LLMClient(settings))
    cache = ExtractionCache(tmp_path / "x.jsonl", tmp_path / "dlq.jsonl")
    art = make_article("Nimbus names CEO", "Dana Ortiz, chief executive of Nimbus Robotics, said...", "2023-10-01")
    recs, stats = await extract_all([art], ex, cache)
    assert stats == {"cached": 0, "extracted": 1, "dead_lettered": 0}
    assert stub_litellm["calls"] == 2
    assert "failed validation" in stub_litellm["messages"][1][-1]["content"]
    assert recs[art.doc_id].extraction.relations[0].relation == "CEO_OF"
    # second run: served from cache, zero calls, zero cost
    recs2, stats2 = await extract_all([art], ex, ExtractionCache(tmp_path / "x.jsonl", tmp_path / "dlq.jsonl"))
    assert stats2["cached"] == 1 and stub_litellm["calls"] == 2


async def test_unrecoverable_output_goes_to_dlq_not_silently_dropped(settings, stub_litellm, tmp_path) -> None:  # type: ignore[no-untyped-def]
    stub_litellm["script"] = ["garbage", "{still garbage"]
    cache = ExtractionCache(tmp_path / "x.jsonl", tmp_path / "dlq.jsonl")
    art = make_article("Broken", "Some text.", "2023-10-02")
    recs, stats = await extract_all([art], LLMExtractor(LLMClient(settings)), cache)
    assert stats["dead_lettered"] == 1 and art.doc_id not in recs
    dlq = [json.loads(line) for line in (tmp_path / "dlq.jsonl").read_text().splitlines()]
    assert dlq[0]["doc_id"] == art.doc_id and dlq[0]["stage"] == "extract"


async def test_retry_repair_keeps_valid_relations_only(settings, stub_litellm, tmp_path) -> None:  # type: ignore[no-untyped-def]
    dangling = {
        "entities": GOOD["entities"],
        "relations": GOOD["relations"]
        + [{"source": "Dana Ortiz", "relation": "FOUNDED", "target": "Undeclared Corp", "quote": "q"}],
    }
    stub_litellm["script"] = [json.dumps(dangling), json.dumps(dangling)]
    cache = ExtractionCache(tmp_path / "x.jsonl", tmp_path / "dlq.jsonl")
    art = make_article("Repair", "x", "2023-10-03")
    recs, _ = await extract_all([art], LLMExtractor(LLMClient(settings)), cache)
    assert [r.relation for r in recs[art.doc_id].extraction.relations] == ["CEO_OF"]


def test_build_facts_provenance_skeleton() -> None:
    art = make_article("Nimbus names CEO", "body", "2023-10-01", source="Example Wire")
    ext = ArticleExtraction(
        entities=[
            ExtractedEntity(name="Nimbus Robotics", type="Organization", aliases=["Nimbus"]),
            ExtractedEntity(name="Dana Ortiz", type="Person"),
        ],
        relations=[ExtractedRelation(source="Dana Ortiz", relation="CEO_OF", target="Nimbus", quote="q")],
    )
    facts, rejected = build_facts(art, ext)
    types = {(r["type"], r["from_entity"].split(":")[0], r["to_entity"].split(":")[0]) for r in facts["relations"]}
    assert ("PUBLISHED", "publisher", "article") in types
    assert ("MENTIONS", "article", "person") in types
    assert ("CEO_OF", "person", "organization") in types  # alias resolved to the declared entity
    assert rejected == []
