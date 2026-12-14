"""JSON-LD export of an entity card: FIBO IRIs where mapped, schema.org / PROV-O where FIBO has no term.

Each fact becomes an rdf:Statement (so it can carry current/superseded state, time and lineage); its predicate is
the FIBO property when one is mapped. Every source article is a schema:NewsArticle the statement
prov:wasDerivedFrom.
"""

from __future__ import annotations

from typing import Any
from urllib.parse import quote

from . import fibo

_PV = fibo.PREFIXES["pv"]
_S = fibo.PREFIXES["schema"]
_P = fibo.PREFIXES["prov"]
_R = fibo.PREFIXES["rdf"]


def _id(kind: str, raw: str) -> str:
    return f"{_PV}{kind}:{quote(str(raw), safe='')}"


def _source(lin: dict[str, Any]) -> dict[str, Any]:
    node: dict[str, Any] = {
        "@id": lin.get("url") or _id("source", lin.get("source_id") or "unknown"),
        "@type": _S + "NewsArticle",
    }
    for key, prop in (("title", "headline"), ("published_at", "datePublished"), ("publisher", "publisher")):
        if lin.get(key):
            node[_S + prop] = lin[key]
    return node


def _statement(subject: str, f: dict[str, Any]) -> dict[str, Any]:
    other = _id("entity", f["other"]["id"])
    s, o = (subject, other) if f["direction"] == "out" else (other, subject)
    st: dict[str, Any] = {
        "@id": _id("relation", f["relation_id"]),
        "@type": _R + "Statement",
        _R + "subject": {"@id": s},
        _R + "predicate": {"@id": f["fibo_property"]},
        _R + "object": {"@id": o},
        _PV + "relation": f["relation"],
        _PV + "current": f["current"],
        _P + "wasDerivedFrom": [_source(x) for x in f["lineage"]],
    }
    if f.get("event_time"):
        st[_P + "generatedAtTime"] = f["event_time"]
    if f.get("superseded_by"):
        st[_P + "wasInvalidatedBy"] = {"@id": _id("relation", f["superseded_by"])}
    return st


def to_jsonld(card: dict[str, Any]) -> dict[str, Any]:
    """A self-contained JSON-LD document (expanded IRIs, prefixes in @context for readers)."""
    ctx = {k: v for k, v in fibo.PREFIXES.items()}
    if not card.get("found"):
        return {"@context": ctx, "@graph": [], _PV + "query": card.get("query"), _PV + "found": False}
    me = _id("entity", card["entity_id"])
    ft = card.get("fibo_type") or {}
    term = fibo.ENTITY_TYPES.get(card.get("provenant_type") or "")
    types = [t for t in (ft.get("iri"), term.fallback if term else None) if t] or [_S + "Thing"]
    entity: dict[str, Any] = {"@id": me, "@type": types, _S + "name": card["canonical_name"]}
    if card.get("aliases"):
        entity[_S + "alternateName"] = card["aliases"]
    facts = card["facts"]["current"] + card["facts"]["superseded"]
    others = {f["other"]["id"]: f["other"] for f in facts}
    nodes = [{"@id": _id("entity", i), _S + "name": o.get("name") or i} for i, o in others.items()]
    san = card.get("sanctions") or {}
    for m in san.get("matches", []) if san.get("strong_match") else []:
        nodes.append(
            {
                "@id": _id("sanction", m.get("id") or m.get("name")),
                "@type": _S + "Thing",
                _S + "name": m.get("name"),
                _PV + "lists": m.get("lists"),
                _PV + "score": m.get("score"),
            }
        )
        entity.setdefault(_PV + "designatedOn", []).append({"@id": nodes[-1]["@id"]})
    return {"@context": ctx, "@graph": [entity, *nodes, *(_statement(me, f) for f in facts)]}
