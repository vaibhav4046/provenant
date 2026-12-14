"""Sanctions screening over the OpenSanctions "sanctions" collection, stored in HydraDB namespace `sanctions`.

Each entity is a `SanctionEntity` node; every name/alias word is a `SanctionToken` row ({token, eid}) so a screen
is one index seek per query word, then the candidate entities by id. Scoring is deterministic: an exact
(normalised) name or alias hit scores 1.0, otherwise the Jaccard overlap of the word sets. Nothing calls an LLM.
Data: OpenSanctions (CC BY-NC 4.0), loaded by scripts/load_sanctions.py.
"""

from __future__ import annotations

import asyncio
import hashlib
import re
import unicodedata
from typing import Any

from selfgraph import HydraDBStore

from .graph_store import make_store

SANCTIONS_NS = "sanctions"
ENTITY_LABEL = "SanctionEntity"
TOKEN_LABEL = "SanctionToken"
META_LABEL = "SanctionLoadMeta"
STRONG_MATCH_SCORE = 0.85  # >= this: HALT_FOR_HUMAN_DECISION
MIN_REPORT_SCORE = 0.25
TOKEN_SEEK_LIMIT = 500  # entities read per query word (very common words like "mohammad" are capped)
MAX_QUERY_CHARS = 300
# Watchlists name companies and people: these skip vessels, aircraft and securities that share a name.
PARTY_SCHEMAS = frozenset({"Person", "Organization", "Company", "LegalEntity", "PublicBody"})
# Legal-form and filler words: they match half the list and say nothing about identity.
# fmt: off
STOPWORDS = frozenset({
    "the", "of", "and", "for", "a", "an", "co", "corp", "corporation", "company", "inc", "incorporated", "ltd",
    "limited", "llc", "plc", "sa", "ag", "gmbh", "jsc", "ojsc", "pjsc", "ooo", "zao", "oao", "llp", "lp", "bv", "nv",
    "spa", "srl", "sarl", "group", "holding", "holdings", "international", "trading", "de", "la", "el",
})
# fmt: on


def node_id(ns: str, sid: str) -> int:
    """Integer node key, hashed with the namespace (same scheme as SelfGraph) so namespaces never collide."""
    return int.from_bytes(hashlib.blake2b(f"{ns}\x00{sid}".encode(), digest_size=8).digest(), "big") >> 1


def normalise(text: str) -> str:
    """Accent-free, casefolded, punctuation-free, single-spaced."""
    s = unicodedata.normalize("NFKD", str(text or ""))
    s = "".join(c for c in s if not unicodedata.combining(c)).casefold()
    return " ".join(re.sub(r"[^\w]+", " ", s).replace("_", " ").split())


def tokens(text: str) -> frozenset[str]:
    return frozenset(t for t in normalise(text).split() if len(t) > 1 and t not in STOPWORDS)


def split_list(field: str) -> list[str]:
    return [x.strip() for x in str(field or "").split(";") if x.strip()]


def score_names(query: str, name: str, aliases: list[str]) -> tuple[float, str, str]:
    """(score, matched name, why) for the best of the entity's name and aliases."""
    qn, qt = normalise(query), tokens(query)
    best: tuple[float, str, str] = (0.0, "", "no shared name words")
    for cand in (name, *aliases):
        if qn and normalise(cand) == qn:
            kind = "primary name" if cand == name else "alias"
            return 1.0, cand, f"exact {kind} hit: '{cand}'"
        ct = tokens(cand)
        if not qt or not ct:
            continue
        shared = qt & ct
        s = round(len(shared) / len(qt | ct), 3)
        if s > best[0]:
            best = (s, cand, f"{len(shared)}/{len(qt | ct)} name words shared with '{cand}': {sorted(shared)}")
    return best


def rank(
    query: str, entities: list[dict[str, Any]], limit: int = 10, schemas: frozenset[str] | None = None
) -> list[dict[str, Any]]:
    """Score candidate entity rows (as stored) and return the best `limit`, strongest first."""
    out = []
    for e in entities:
        if schemas is not None and e.get("schema") not in schemas:
            continue
        s, matched, why = score_names(query, str(e.get("name") or ""), split_list(e.get("aliases") or ""))
        if s < MIN_REPORT_SCORE:
            continue
        out.append(
            {
                "entity_id": e.get("sid"),
                "name": e.get("name"),
                "schema": e.get("schema"),
                "matched_name": matched,
                "score": s,
                "strong_match": s >= STRONG_MATCH_SCORE,
                "lists": split_list(e.get("datasets") or ""),
                "programs": split_list(e.get("programs") or ""),
                "countries": split_list(e.get("countries") or ""),
                "first_seen": e.get("first_seen"),
                "last_seen": e.get("last_seen"),
                "why": why,
            }
        )
    out.sort(key=lambda m: (-m["score"], str(m["name"]), str(m["entity_id"])))
    return out[:limit]


_ENTITY_COLS = (
    "n.sid AS sid, n.name AS name, n.aliases AS aliases, n.schema AS schema, n.datasets AS datasets, "
    "n.programs AS programs, n.countries AS countries, n.first_seen AS first_seen, n.last_seen AS last_seen"
)


async def candidates(store: HydraDBStore, query: str, ns: str = SANCTIONS_NS) -> list[dict[str, Any]]:
    """Index seek per query word on SanctionToken, then the entities by integer id (also a seek)."""
    words = sorted(tokens(query))
    if not words:
        return []

    async def seek(word: str) -> list[int]:
        res = await store.run_cypher(
            f"MATCH (t:{TOKEN_LABEL} {{token: $tok}}) WHERE NOT t.ns <> $ns RETURN t.eid AS eid LIMIT $lim",
            {"tok": word, "ns": ns, "lim": TOKEN_SEEK_LIMIT},
        )
        return [int(r["eid"]) for r in res.rows]

    ids = sorted({i for part in await asyncio.gather(*(seek(w) for w in words)) for i in part})
    if not ids:
        return []
    rows: list[dict[str, Any]] = []
    for i in range(0, len(ids), 256):
        res = await store.run_cypher(
            f"MATCH (n:{ENTITY_LABEL}) WHERE n.id IN $ids AND NOT n.ns <> $ns RETURN {_ENTITY_COLS}",
            {"ids": ids[i : i + 256], "ns": ns},
        )
        rows.extend(dict(r) for r in res.rows)
    return rows


async def screen(
    name: str, limit: int = 10, store: HydraDBStore | None = None, schemas: frozenset[str] | None = None
) -> dict[str, Any]:
    """Screen one name against the sanctions namespace (optionally only these entity schemas).

    Opens (and closes) its own store when none is given."""
    query = " ".join(str(name or "").split())[:MAX_QUERY_CHARS]
    if not tokens(query):
        raise ValueError("name has no searchable words")
    own = store is None
    st = store or make_store()
    try:
        matches = rank(query, await candidates(st, query), max(1, min(int(limit), 50)), schemas)
    finally:
        if own:
            await st.close()
    strong = [m for m in matches if m["strong_match"]]
    return {
        "query": query,
        "namespace": SANCTIONS_NS,
        "threshold": STRONG_MATCH_SCORE,
        "strong_match": bool(strong),
        "cited_lists": sorted({lst for m in strong for lst in m["lists"]}),
        "matches": matches,
        "source": "OpenSanctions sanctions collection (CC BY-NC 4.0)",
        "llm_tokens_used": 0,
    }


async def screen_graph_entities(names: list[str], limit: int = 5) -> list[dict[str, Any]]:
    """Screen entity names taken from the news graph, sharing one store connection."""
    store = make_store()
    try:
        return [await screen(n, limit, store, PARTY_SCHEMAS) for n in names if tokens(n)]
    finally:
        await store.close()


async def loaded_count(store: HydraDBStore | None = None) -> int | None:
    """Entity count recorded by the last completed load (a one-row seek), or None if never loaded."""
    own = store is None
    st = store or make_store()
    try:
        res = await st.run_cypher(
            f"MATCH (m:{META_LABEL} {{id: $id}}) RETURN m.entities AS n", {"id": node_id(SANCTIONS_NS, "meta")}
        )
        return int(res.rows[0]["n"]) if res.rows else None
    finally:
        if own:
            await st.close()
