"""Entity 360: one object per entity, with lineage for every fact. 0 LLM tokens, read-only.

Reads (all through `Reader`): the entity by name, its typed edges (current and retired), the owners up to
MAX_CHAIN_HOPS hops, the names of linked entities and the Evidence nodes behind each relation. The article
behind an Evidence node comes from the ingestion manifest. Sanctions come from screening.screen, decisions from
the tickets table, audit hashes from the decision audit chain. Nothing here writes to HydraDB.
"""

from __future__ import annotations

import asyncio
import json
from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any, Protocol

from .. import audit
from ..governance import Evidence, decide
from ..schema import RELATION_TYPES
from . import fibo
from .model import LINK_OF_RELATION

MAX_CHAIN_HOPS = 3
MAX_LINKED = 60  # names / evidence read for at most this many linked ids per card
SCREEN_TIMEOUT_S = 8.0
_SKIP = frozenset({"MENTIONS", "PUBLISHED", "CO_MENTIONED"})  # provenance skeleton, not facts
_OWNERSHIP = frozenset({"OWNS", "CONTROLS"})
_OFFICER = frozenset({"CEO_OF"})
_TO_ONE = {r["type"] for r in RELATION_TYPES if r["to"].get("max_count") == 1}


class Reader(Protocol):
    async def find(self, name: str) -> dict[str, Any] | None: ...  # {id, name, type, aliases}
    async def edges(self, ids: list[str]) -> list[dict[str, Any]]: ...  # graph_store.edges_around rows
    async def names(self, ids: list[str]) -> dict[str, dict[str, Any]]: ...  # id -> {name, type}
    async def evidence(self, rids: list[str]) -> dict[str, list[dict[str, Any]]]: ...  # rid -> Evidence props


class HydraReader:
    """Reader over a live SelfGraph on HydraDB. Every lookup is an index seek or an anchored edge read."""

    def __init__(self, graph: Any) -> None:
        self.graph = graph

    async def find(self, name: str) -> dict[str, Any] | None:
        res = await self.graph.search(name, kinds=["entity"], k=5)
        ents = [h.entity for h in res.hits if h.entity is not None]
        low = name.strip().lower()
        best = next((e for e in ents if low in {e.name.lower(), *(a.lower() for a in e.aliases)}), None)
        best = best or (ents[0] if ents else None)
        return None if best is None else {"id": best.id, "name": best.name, "type": best.type, "aliases": best.aliases}

    async def edges(self, ids: list[str]) -> list[dict[str, Any]]:
        from ..graph_store import edges_around

        return await edges_around(self.graph, ids, limit=400)

    async def names(self, ids: list[str]) -> dict[str, dict[str, Any]]:
        from selfgraph._serde import L_ENTITY

        if not ids:
            return {}
        ids = ids[:MAX_LINKED]  # same id lookup SeekingHydraDBStore uses for seed entities
        rows = await self.graph.store.match_nodes(self.graph.namespace, L_ENTITY, any_of={"id": ids}, limit=len(ids))
        return {str(r["id"]): {"name": r.get("name"), "type": r.get("type")} for r in rows}

    async def evidence(self, rids: list[str]) -> dict[str, list[dict[str, Any]]]:
        from selfgraph._serde import L_EVIDENCE

        if not rids:
            return {}
        rows = await self.graph.store.match_nodes(
            self.graph.namespace, L_EVIDENCE, any_of={"target_id": rids[:MAX_LINKED]}, limit=1000
        )
        out: dict[str, list[dict[str, Any]]] = {}
        for r in rows:
            out.setdefault(str(r["target_id"]), []).append(r)
        return out


def latest_revisions(edges: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """One row per relation id: its highest revision decides current vs superseded."""
    best: dict[str, dict[str, Any]] = {}
    for e in edges:
        rid = str(e.get("rid") or e.get("id"))
        if rid not in best or int(e.get("revision") or 0) > int(best[rid].get("revision") or 0):
            best[rid] = {**e, "rid": rid}
    return sorted(best.values(), key=lambda e: (str(e.get("event_time") or ""), e["rid"]))


def _successor(old: dict[str, Any], current: list[dict[str, Any]]) -> dict[str, Any] | None:
    """The current fact that replaced `old`: same functional side (schema max_count) and relation."""
    rel = old["rel"]
    for e in current:
        if e["rel"] != rel or e["rid"] == old["rid"]:
            continue
        if rel in _TO_ONE and e["dst"] == old["dst"] and e["src"] != old["src"]:
            return e
        if rel not in _TO_ONE and e["src"] == old["src"] and e["dst"] != old["dst"]:
            return e
    return None


def _lineage(rid: str, ev: dict[str, list[dict[str, Any]]], articles: dict[str, dict[str, Any]]) -> list[dict]:
    out = []
    for r in ev.get(rid, []):
        sid = str(r.get("source_id") or "")
        meta = articles.get(sid, {})
        out.append(
            {
                "source_id": sid,
                "title": meta.get("title"),
                "url": meta.get("url"),
                "published_at": meta.get("published_at"),
                "publisher": meta.get("source"),
                "source_version": r.get("source_version"),
                "quote": r.get("quote"),
            }
        )
    return out


def _fact(e: dict[str, Any], me: str, names: dict, ev: dict, articles: dict) -> dict[str, Any]:
    outgoing = e["src"] == me
    other = e["dst"] if outgoing else e["src"]
    lt = LINK_OF_RELATION.get(e["rel"])
    return {
        "relation": e["rel"],
        "direction": "out" if outgoing else "in",
        "link_type": lt.name if lt else None,
        "other": {"id": other, **names.get(other, {"name": other.split(":", 1)[-1], "type": None})},
        "event_time": e.get("event_time"),
        "current": bool(e.get("current")),
        "relation_id": e["rid"],
        "revision": e.get("revision"),
        "fibo_property": fibo.relation_iri(e["rel"]),
        "lineage": _lineage(e["rid"], ev, articles),
    }


def _audit_hashes(ticket_ids: set[str], path: Path | None = None) -> dict[str, str]:
    """ticket id -> hash of the latest audit record that names it (triage.decided, ticket.disposed)."""
    p = path or audit.AUDIT_PATH
    out: dict[str, str] = {}
    if not ticket_ids or not p.exists():
        return out
    with p.open(encoding="utf-8") as f:  # ponytail: linear scan of the chain; index by ticket if it grows large
        for line in f:
            if not any(t in line for t in ticket_ids):
                continue
            rec = json.loads(line)
            tid = (rec.get("payload") or {}).get("ticket_id")
            if tid in ticket_ids:
                out[tid] = rec["record_hash"]
    return out


def _decisions(store: Any, name: str) -> list[dict[str, Any]]:
    if store is None:
        return []
    rows = store.query_tickets(status=None, q=name, limit=50)["items"]
    hashes = _audit_hashes({t["id"] for t in rows})
    keep = ("id", "status", "risk_tier", "rules", "summary", "disposition", "reviewer", "created", "decided")
    return [{**{k: t.get(k) for k in keep}, "audit_record_hash": hashes.get(t["id"])} for t in rows]


async def _sanctions(name: str, screen: Callable[[str], Awaitable[dict[str, Any]]] | None) -> dict[str, Any]:
    if screen is None:
        return {"status": "not_checked"}
    try:
        got = await asyncio.wait_for(screen(name), SCREEN_TIMEOUT_S)
    except Exception as exc:  # noqa: BLE001 - screening is additive; the card still renders, marked unchecked
        return {"status": "unavailable", "error": type(exc).__name__}
    return {"status": "strong_match" if got.get("strong_match") else "checked", **got}


async def _owner_chain(reader: Reader, start: str, first: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Current OWNS/CONTROLS edges pointing at `start`, then at those owners, up to MAX_CHAIN_HOPS hops."""
    chain: list[dict[str, Any]] = []
    frontier, seen, edges = {start}, {start}, first
    for hop in range(1, MAX_CHAIN_HOPS + 1):
        ups = [e for e in latest_revisions(edges) if e["rel"] in _OWNERSHIP and e["current"] and e["dst"] in frontier]
        for e in ups:
            chain.append({"hop": hop, **e})
        frontier = {e["src"] for e in ups} - seen
        seen |= frontier
        if not frontier or hop == MAX_CHAIN_HOPS:
            break
        edges = await reader.edges(sorted(frontier))
    return chain


async def entity_card(
    name: str,
    reader: Reader,
    articles: dict[str, dict[str, Any]] | None = None,
    store: Any = None,
    screen: Callable[[str], Awaitable[dict[str, Any]]] | None = None,
) -> dict[str, Any]:
    """Everything known about one entity, each fact with its source articles. Raises ValueError on a bad name."""
    name = " ".join(str(name or "").split())
    if not 1 <= len(name) <= 200:
        raise ValueError("name must be 1-200 characters")
    articles = articles or {}
    ent = await reader.find(name)
    if ent is None:
        return {
            "query": name,
            "found": False,
            "decisions": _decisions(store, name),
            "sanctions": await _sanctions(name, screen),
            "llm_tokens_used": 0,
        }
    me = ent["id"]
    raw = await reader.edges([me])
    edges = [e for e in latest_revisions(raw) if e["rel"] not in _SKIP]
    chain = await _owner_chain(reader, me, raw)
    rids = sorted({e["rid"] for e in edges} | {c["rid"] for c in chain})
    linked = sorted({x for e in edges + chain for x in (e["src"], e["dst"])} - {me})
    names, ev = await asyncio.gather(reader.names(linked), reader.evidence(rids))
    facts = [_fact(e, me, names, ev, articles) for e in edges]
    current = [e for e in edges if e["current"]]
    superseded = []
    for e, f in zip(edges, facts, strict=True):
        if not e["current"]:
            nxt = _successor(e, current)
            superseded.append({**f, "superseded_by": nxt["rid"] if nxt else None})
    sanctions = await _sanctions(ent["name"], screen)
    hits = [sanctions] if sanctions.get("matches") else []
    quotes = sorted({x["quote"] for f in facts for x in f["lineage"] if x.get("quote")})  # keyword rules read text
    dec = decide(Evidence({"verdict": "answerable"}, edges, quotes, sanctions_hits=hits, question=ent["name"]))
    ptype = ent.get("type") or ""
    term = fibo.CLASSES["LegalEntity"] if ptype == "Organization" else fibo.ENTITY_TYPES.get(ptype)
    return {
        "query": name,
        "found": True,
        "entity_id": me,
        "canonical_name": ent["name"],
        "provenant_type": ptype,
        "fibo_type": {"iri": term.iri, "label": term.label, "verified": term.verified} if term else None,
        "aliases": list(ent.get("aliases") or []),
        "facts": {"current": [f for f in facts if f["current"]], "superseded": superseded},
        "ownership_chain": [
            {
                "hop": c["hop"],
                "relation": c["rel"],
                "owner": {"id": c["src"], **names.get(c["src"], {})},
                "owned": {"id": c["dst"], **names.get(c["dst"], {})},
                "event_time": c.get("event_time"),
                "relation_id": c["rid"],
                "lineage": _lineage(c["rid"], ev, articles),
            }
            for c in chain
        ],
        "officers": [f for f in facts if f["relation"] in _OFFICER and f["direction"] == "in"],
        "adverse_events": {
            "risk_tier": dec.risk_tier,
            "triggered_rules": list(dec.triggered_rules),
            "reasons": list(dec.escalation_reasons),
            "temporal_alerts": list(dec.temporal_alerts),
        },
        "sanctions": sanctions,
        "decisions": _decisions(store, ent["name"]),
        "lineage_complete": all(f["lineage"] for f in facts),
        "llm_tokens_used": 0,
    }


async def card_for(h: Any, name: str, screen: Callable[[str], Awaitable[dict[str, Any]]] | None = None) -> dict:
    """entity_card wired to a Harness: its graph, manifest and ticket store. Default screen: OpenSanctions."""
    from .. import screening

    return await entity_card(
        name, HydraReader(h.system.graph), h.system.manifest.articles, h.store, screen or screening.screen
    )
