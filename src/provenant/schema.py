"""News & corporate-intelligence ontology for SelfGraph.

Small on purpose: 8 entity types, ~20 relation types. Three ideas matter:
  * aliases   rewrite what an extractor says ("Company") into our type ("Organization") before ids are made;
  * synonyms  let check_answerable/retrieve connect question words ("firm", "chief executive") to types;
  * max_count marks functional facts (one CEO per org, one club per player) so a newer article
    SUPERSEDES the older fact instead of piling up contradictions. Old facts stay readable via `as_of`.
Nothing here mentions a benchmark entity, query, or answer.
"""

from __future__ import annotations

from typing import Any

from selfgraph import Schema

SCHEMA_VERSION = "pg-schema-v1"

ENTITY_TYPES: list[dict[str, Any]] = [
    {
        "name": "Organization",
        "aliases": ["Company", "Org", "ORG", "Corporation", "Business", "Team", "Agency"],
        "synonyms": ["firm", "startup", "regulator", "government", "club", "brand", "institution"],
        "description": "company, regulator, government body, sports team or other institution",
    },
    {
        "name": "Publisher",
        "parent": "Organization",
        "synonyms": ["outlet", "publication", "newspaper", "news site", "magazine"],
        "description": "the news outlet that published an article",
    },
    {
        "name": "Person",
        "aliases": ["PERSON", "People", "Individual"],
        "synonyms": ["executive", "founder", "official", "athlete", "player", "coach", "politician"],
    },
    {
        "name": "Product",
        "aliases": ["PRODUCT", "Service", "Platform", "Device"],
        "synonyms": ["app", "drug", "software", "model", "gadget", "game console"],
    },
    {
        "name": "Event",
        "aliases": ["EVENT"],
        "synonyms": [
            "acquisition",
            "lawsuit",
            "earnings",
            "launch",
            "policy",
            "incident",
            "deal",
            "match",
            "tournament",
            "trial",
            "election",
        ],
    },
    {"name": "Location", "aliases": ["Place", "GPE", "LOC", "Country", "City"], "synonyms": ["region", "state"]},
    {
        "name": "Metric",
        "aliases": ["MONEY", "PERCENT"],
        "synonyms": ["revenue", "valuation", "price", "score", "stake", "fine"],
    },
    {"name": "Article", "synonyms": ["article", "report", "story", "news piece"]},
]

_ORG = ["Organization"]
_PERSON = ["Person"]
_ANY = ["Organization", "Person", "Product", "Event", "Location", "Metric"]

RELATION_TYPES: list[dict[str, Any]] = [
    # provenance skeleton (deterministic, from corpus metadata)
    {"type": "PUBLISHED", "from": {"types": ["Publisher"]}, "to": {"types": ["Article"], "max_count": 1}},
    {"type": "MENTIONS", "from": {"types": ["Article"]}, "to": {"types": _ANY}},
    # functional facts: a newer article supersedes the older one
    {
        "type": "CEO_OF",
        "synonyms": ["chief executive", "leads", "runs", "head of"],
        "from": {"types": _PERSON},
        "to": {"types": _ORG, "max_count": 1},
    },
    {
        "type": "PLAYS_FOR",
        "synonyms": ["signed with", "joined"],
        "from": {"types": _PERSON, "max_count": 1},
        "to": {"types": _ORG},
    },
    {
        "type": "COACHES",
        "synonyms": ["manager of", "head coach"],
        "from": {"types": _PERSON, "max_count": 1},
        "to": {"types": _ORG},
    },
    {"type": "HAS_STATUS", "synonyms": ["status"], "from": {"types": _ANY, "max_count": 1}, "to": {"types": _ANY}},
    # non-functional facts
    {
        "type": "WORKS_FOR",
        "synonyms": ["employed by", "executive at"],
        "from": {"types": _PERSON},
        "to": {"types": _ORG},
    },
    {
        "type": "FOUNDED",
        "synonyms": ["founder of", "co-founded", "started"],
        "from": {"types": _PERSON + _ORG},
        "to": {"types": _ORG + ["Product"]},
    },
    {
        "type": "ACQUIRED",
        "synonyms": ["bought", "purchased", "takeover"],
        "from": {"types": _ORG + _PERSON},
        "to": {"types": _ORG + ["Product"]},
    },
    {
        "type": "INVESTED_IN",
        "synonyms": ["funded", "backed", "stake in"],
        "from": {"types": _ORG + _PERSON},
        "to": {"types": _ORG},
    },
    {
        "type": "PARTNERED_WITH",
        "synonyms": ["partnership", "collaborated"],
        "from": {"types": _ORG},
        "to": {"types": _ORG},
    },
    {
        "type": "SUED",
        "synonyms": ["lawsuit against", "filed suit", "accused"],
        "from": {"types": _ANY},
        "to": {"types": _ANY},
    },
    {"type": "COMPETES_WITH", "synonyms": ["rival", "competitor"], "from": {"types": _ANY}, "to": {"types": _ANY}},
    {
        "type": "LAUNCHED",
        "synonyms": ["released", "unveiled", "introduced"],
        "from": {"types": _ORG + _PERSON},
        "to": {"types": ["Product", "Event"]},
    },
    {
        "type": "OWNS",
        "synonyms": ["owner of", "parent company"],
        "from": {"types": _ORG + _PERSON},
        "to": {"types": _ORG + ["Product"]},
    },
    {
        "type": "REGULATES",
        "synonyms": ["investigated", "fined", "probe"],
        "from": {"types": _ORG},
        "to": {"types": _ANY},
    },
    {
        "type": "LOCATED_IN",
        "synonyms": ["based in", "headquartered"],
        "from": {"types": _ANY},
        "to": {"types": ["Location"]},
    },
    {"type": "DEFEATED", "synonyms": ["beat", "won against"], "from": {"types": _ANY}, "to": {"types": _ANY}},
    {
        "type": "PARTICIPATED_IN",
        "synonyms": ["took part", "involved in"],
        "from": {"types": _ANY},
        "to": {"types": ["Event"]},
    },
    {
        "type": "REPORTED",
        "synonyms": ["announced", "said", "stated", "disclosed"],
        "from": {"types": _ANY},
        "to": {"types": _ANY},
    },
    {
        "type": "HAS_METRIC",
        "synonyms": ["valued at", "revenue of", "price of"],
        "from": {"types": _ANY},
        "to": {"types": ["Metric"]},
    },
    {"type": "RELATED_TO", "from": {"types": _ANY}, "to": {"types": _ANY}},
    {"type": "CO_MENTIONED", "from": {"types": _ANY}, "to": {"types": _ANY}},
]

RELATION_NAMES = tuple(sorted(r["type"] for r in RELATION_TYPES))
EXTRACTABLE_ENTITY_TYPES = ("Organization", "Person", "Product", "Event", "Location", "Metric")
EXTRACTABLE_RELATIONS = tuple(r for r in RELATION_NAMES if r not in {"PUBLISHED", "MENTIONS", "CO_MENTIONED"})
FUNCTIONAL_RELATIONS = tuple(
    sorted(r["type"] for r in RELATION_TYPES if r["from"].get("max_count") == 1 or r["to"].get("max_count") == 1)
)


def build_schema() -> Schema:
    entities: Any = ENTITY_TYPES
    relations: Any = RELATION_TYPES
    return Schema(entities=entities, relations=relations)


_TYPE_LOOKUP: dict[str, str] = {}
for _t in ENTITY_TYPES:
    _TYPE_LOOKUP[_t["name"].lower()] = _t["name"]
    for _a in _t.get("aliases", []):
        _TYPE_LOOKUP[_a.lower()] = _t["name"]


def canonical_type(raw: str) -> str | None:
    """Map an extractor's type label to a schema type, or None if it is not one of ours."""
    return _TYPE_LOOKUP.get(raw.strip().lower())
