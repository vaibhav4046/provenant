"""Sanctions, AML and beneficial-ownership pack: POL-007..010, POL-021, POL-022."""

from __future__ import annotations

import re
from collections.abc import Iterator
from typing import Any

from .base import OWNERSHIP_RELS, Evidence, Pack, Trigger, all_texts, pack_rule

SANCTIONS_STRONG_SCORE = 0.85  # same threshold as screening.STRONG_MATCH_SCORE (not imported: keeps this pure)
SANCTIONS_POSSIBLE_SCORE = 0.5
MAX_OWNERSHIP_HOPS = 6
BO_THRESHOLD_PCT = 25.0  # AMLR Art. 52(1); 31 CFR 1010.230(d)(1)
OFAC_BLOCKED_PCT = 50.0  # OFAC 50 Percent Rule
_PEP = re.compile(r"\b(politically exposed|peps?|ministers?|senators?|member of parliament|head of state)\b", re.I)

URL_OCC = "https://www.occ.gov/news-issuances/bulletins/2023/bulletin-2023-17.html"
URL_SDN = "https://sanctionslist.ofac.treas.gov/Home/static/sdn.html"
URL_CDD = "https://www.law.cornell.edu/cfr/text/31/1010.230"
URL_FATF = (
    "https://www.fatf-gafi.org/content/dam/fatf-gafi/recommendations/"
    "FATF%20Recommendations%202012.pdf.coredownload.inline.pdf"
)
URL_OFAC50 = "https://ofac.treasury.gov/faqs/401"
URL_AMLR = "http://data.europa.eu/eli/reg/2024/1624/oj"


def _sanction_matches(ev: Evidence) -> Iterator[tuple[str, dict[str, Any]]]:
    """(screened name, match row) from screen() results ({query, matches: [...]}) or bare match rows."""
    for h in ev.sanctions_hits:
        rows = h["matches"] if isinstance(h.get("matches"), list) else [h]
        for m in rows:
            yield str(h.get("query") or m.get("name") or "?"), m


def _is_strong(m: dict[str, Any]) -> bool:
    return bool(m.get("strong_match")) or float(m.get("score") or 0) >= SANCTIONS_STRONG_SCORE


def _path_entities(ev: Evidence) -> set[str]:
    return {str(e.get(k) or "").lower() for e in ev.edges for k in ("src", "dst")} - {""}


def _sanctions_strong(ev: Evidence, _: list[Trigger]) -> str | None:
    for q, m in _sanction_matches(ev):
        if _is_strong(m):
            where = "on reasoning path" if q.lower() in _path_entities(ev) else "screened entity"
            lists = ", ".join(m.get("lists") or ()) or "list not given"
            return f"sanctions match '{q}' ~ '{m.get('matched_name') or m.get('name')}' ({lists}); {where}"
    return None


def _sanctions_possible(ev: Evidence, _: list[Trigger]) -> str | None:
    for q, m in _sanction_matches(ev):
        if not _is_strong(m) and float(m.get("score") or 0) >= SANCTIONS_POSSIBLE_SCORE:
            return f"possible sanctions match '{q}' ~ '{m.get('name')}' (score {float(m['score']):.2f}): disposition"
    return None


def _ownership_chain(ev: Evidence) -> tuple[int, str]:
    """(longest OWNS/CONTROLS chain in hops, its root) over current edges, cycle-safe."""
    adj: dict[str, set[str]] = {}
    for e in ev.edges:
        if str(e.get("rel", "")).upper() in OWNERSHIP_RELS and e.get("current", True):
            adj.setdefault(str(e.get("src")), set()).add(str(e.get("dst")))

    def depth(n: str, seen: frozenset[str]) -> int:  # ponytail: plain DFS, capped hops; memoise if edges grow
        if len(seen) >= MAX_OWNERSHIP_HOPS:
            return 0
        return max((1 + depth(m, seen | {n}) for m in adj.get(n, ()) if m not in seen and m != n), default=0)

    return max(((depth(n, frozenset()), n) for n in adj), default=(0, ""))


def _layered_ownership(ev: Evidence, _: list[Trigger]) -> str | None:
    hops, root = _ownership_chain(ev)
    return (
        f"ownership chain of {hops} hops from '{root}': identify the ultimate beneficial owner" if hops >= 2 else None
    )


def _pep_ownership(ev: Evidence, _: list[Trigger]) -> str | None:
    if not any(str(e.get("rel", "")).upper() in OWNERSHIP_RELS for e in ev.edges):
        return None
    for t in all_texts(ev):
        if m := _PEP.search(t):
            return f"PEP indicator '{m.group(0)}' in evidence with an ownership/control edge on path: EDD"
    return None


def _stakes(ev: Evidence) -> dict[str, dict[str, float]]:
    """owned -> {owner: pct}, from Evidence.ownership and from OWNS/CONTROLS edges that carry a 'pct'."""
    rows = [*ev.ownership]
    rows += [
        {"owner": e.get("src"), "owned": e.get("dst"), "pct": e["pct"]}
        for e in ev.edges
        if str(e.get("rel", "")).upper() in OWNERSHIP_RELS and e.get("current", True) and "pct" in e
    ]
    out: dict[str, dict[str, float]] = {}
    for r in rows:
        pct = float(r["pct"])
        if not 0 <= pct <= 100:
            raise ValueError(f"ownership pct out of range: {pct}")  # bad data fails closed (POL-006)
        owned, owner = str(r["owned"]).strip().lower(), str(r["owner"]).strip().lower()
        out.setdefault(owned, {})[owner] = max(pct, out.get(owned, {}).get(owner, 0.0))
    return out


def _ofac_aggregate(ev: Evidence, _: list[Trigger]) -> str | None:
    """OFAC FAQ 401: blocked status propagates to any entity 50%+ owned in the aggregate by blocked persons."""
    stakes = _stakes(ev)
    blocked = {q.strip().lower() for q, m in _sanction_matches(ev) if _is_strong(m)}
    if not stakes or not blocked:
        return None
    derived: list[str] = []
    changed = True
    while changed:  # blocked only grows, so this ends after at most len(stakes) rounds
        changed = False
        for owned, owners in stakes.items():
            total = sum(p for o, p in owners.items() if o in blocked)
            if owned not in blocked and total >= OFAC_BLOCKED_PCT:
                blocked.add(owned)
                derived.append(f"'{owned}' ({total:g}% owned by blocked persons)")
                changed = True
    return "blocked by the 50 Percent Rule: " + "; ".join(derived) if derived else None


def _effective_interest(stakes: dict[str, dict[str, float]]) -> dict[tuple[str, str], float]:
    """(owner, entity) -> % interest: multiply along each chain, add the chains (AMLR Art. 52(1))."""
    owns: dict[str, dict[str, float]] = {}
    for owned, owners in stakes.items():
        for owner, pct in owners.items():
            owns.setdefault(owner, {})[owned] = pct / 100
    out: dict[tuple[str, str], float] = {}

    def walk(root: str, node: str, share: float, seen: frozenset[str]) -> None:  # ponytail: path enumeration, capped
        for child, pct in owns.get(node, {}).items():
            if child in seen or len(seen) > MAX_OWNERSHIP_HOPS:
                continue
            out[(root, child)] = out.get((root, child), 0.0) + share * pct * 100
            walk(root, child, share * pct, seen | {child})

    for root in owns:
        walk(root, root, 1.0, frozenset({root}))
    return out


def _beneficial_owners(ev: Evidence, _: list[Trigger]) -> str | None:
    """Ultimate owners (nobody in the data owns them) at or over 25%: the candidate beneficial owners."""
    stakes = _stakes(ev)
    hits = sorted(
        (-v, o, e)
        for (o, e), v in _effective_interest(stakes).items()
        if v >= BO_THRESHOLD_PCT - 1e-9 and o not in stakes
    )
    if not hits:
        return None
    shown = "; ".join(f"'{o}' holds {-v:.1f}% of '{e}'" for v, o, e in hits[:3])
    return f"owner(s) at or over {BO_THRESHOLD_PCT:g}% (direct or indirect): identify and verify: {shown}"


_AML = "sanctions_aml"
# fmt: off
PACK = Pack(
    _AML,
    "Sanctions, AML & beneficial ownership",
    "OFAC / UK sanctions; FinCEN CDD rule; EU AMLR; FATF Recommendations 10 and 12",
    "31 CFR 1010.230 (FinCEN CDD); Regulation (EU) 2024/1624 Art. 52; FATF R.10, R.12; OFAC 50 Percent Rule",
    (
        pack_rule(_AML, "POL-007", "Strong sanctions-list match", "CRITICAL", "OFAC SDN / UK sanctions lists",
                  "OCC 2023-17 due diligence: owners 'subject to sanctions by the Office of Foreign Assets Control'",
                  URL_OCC, "data: screening hits", _sanctions_strong),
        pack_rule(_AML, "POL-008", "Possible sanctions match needs disposition", "MEDIUM",
                  "OFAC SDN / UK sanctions lists", "OFAC sanctions screening (partial name match, analyst disposition)",
                  URL_SDN, "data: screening hits", _sanctions_possible),
        pack_rule(_AML, "POL-009", "Layered beneficial ownership (EDD)", "MEDIUM", "FinCEN CDD rule; FATF",
                  "31 CFR 1010.230 (beneficial owners); FATF Recommendation 10", URL_CDD,
                  "structure: OWNS/CONTROLS hops", _layered_ownership),
        pack_rule(_AML, "POL-010", "PEP linked through ownership or control", "HIGH", "FATF",
                  "FATF Recommendation 12 (politically exposed persons)", URL_FATF,
                  "structure + text: ownership edge + PEP term", _pep_ownership),
        pack_rule(_AML, "POL-021", "Entity blocked by aggregated sanctioned ownership", "CRITICAL",
                  "OFAC 50 Percent Rule", "OFAC FAQ 401 (Entities Owned by Blocked Persons, 50% Rule), released "
                  "13 Aug 2014: aggregate direct and indirect ownership by blocked persons", URL_OFAC50,
                  "data: ownership stakes + screening hits", _ofac_aggregate),
        pack_rule(_AML, "POL-022", "Beneficial owner at or over 25%", "MEDIUM", "EU AMLR; FinCEN CDD rule",
                  "Regulation (EU) 2024/1624 (AMLR) Art. 52(1): 25% direct or indirect, chains multiplied and "
                  "added; 31 CFR 1010.230(d)(1): 25 percent or more of the equity interests", URL_AMLR,
                  "data: ownership stakes", _beneficial_owners),
    ),
)
# fmt: on
