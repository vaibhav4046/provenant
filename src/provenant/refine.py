"""Recursive answer refinement for the MCP harness, after Harness² (arXiv 2610.14224), with zero API keys.

Harness² improves an agent's harness in two loops while the model stays fixed:
  task level   - Propose candidate harness edits, Probe each on the same task, Compose / Select from the contrast;
  harness level - distil what was adopted into a persistent library that guides the next task.

Provenant maps this onto the analyst loop. The host AI (Claude, Codex, Copilot, a local model) is the proposer and
executor: it writes one draft per candidate "answer harness" (a strategy brief + an evidence bundle). Provenant is
the probe judge: it scores every draft deterministically against its own HydraDB evidence (no LLM judge), selects
blind, returns the behavioural contrast the host composes from, and keeps a per-domain library of which strategy
wins. Nothing is committed until the host submits the composed answer to provenant_verify_and_commit.
"""

from __future__ import annotations

import json
import re
import secrets
from collections import Counter
from pathlib import Path
from typing import Any

from .generator import citation_report, parse_answer
from .governance import Evidence, decide, pack_settings
from .prompt_contract import check_steps
from .store import current_tenant

LIBRARY_PATH = Path("artifacts/refine_library.json")
MIN_WINS = 3  # a strategy becomes a domain default only after this many blind wins

# Candidate answer harnesses. INV = general edits (any domain), DOM = risk-domain edits. Same idea as Harness²'s
# INV/DOM proposal dimensions, but fixed and auditable so every run is comparable.
CANDIDATES: dict[str, dict[str, str]] = {
    "inv_steps": {
        "dim": "INV",
        "brief": "Write PathTrace, TemporalCheck and CitedVerdict lines; every step cites [n].",
    },
    "inv_minimal": {
        "dim": "INV",
        "brief": "Answer in the fewest words the records prove; one [n] per claim; no extras.",
    },
    "dom_timeline": {
        "dim": "DOM",
        "brief": "List each risk event with its date and [n]; state old and current values for any superseded fact.",
    },
    "dom_precision": {
        "dim": "DOM",
        "brief": "Claim only what two independent records support; mark anything with "
        "one source as unconfirmed; abstain if the path does not connect.",
    },
}
_DOMAINS = {
    "sanctions_aml": ("sanction", "ofac", "kyc", "aml", "pep", "launder", "listed"),
    "third_party": ("vendor", "supplier", "third-party", "third party", "outage", "breach"),
    "credit": ("credit", "rating", "default", "debt", "covenant", "bankrupt"),
    "deals": ("acqui", "merger", "deal", "takeover", "diligence"),
    "leadership": ("ceo", "cfo", "chair", "board", "resign", "appoint", "fired", "ousted"),
}
_NUM = re.compile(r"\d+(?:[.,]\d+)*")


def domain_of(question: str) -> str:
    q = question.lower()
    return next((d for d, kws in _DOMAINS.items() if any(k in q for k in kws)), "general")


def _library(path: Path | None = None) -> dict[str, Any]:
    p = path or LIBRARY_PATH
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except ValueError:  # a torn file must not stop refinement; start a fresh library
        return {}


def ranked_candidates(question: str, k: int = 2, path: Path | None = None) -> list[str]:
    """k INV + k DOM candidates (k<=2), with the domain's proven winner first (harness-level recursion)."""
    k = max(1, min(2, int(k)))
    order = [c for d in ("INV", "DOM") for c in [n for n, v in CANDIDATES.items() if v["dim"] == d][:k]]
    wins = Counter(_library(path).get(domain_of(question), {}).get("wins", {}))
    best = [c for c, n in wins.most_common() if n >= MIN_WINS and c in order][:1]
    return best + [c for c in order if c not in best]


def score_draft(bundle: dict[str, Any], draft: str, rules: tuple = ()) -> dict[str, Any]:
    """Deterministic probe score (0-100) of one draft against its bundle. Components are returned, not hidden."""
    from .harness import _items, _strict_abstention  # local import: harness imports this module's users

    items = _items(bundle["items"])
    short, evidence = parse_answer(draft)
    abstained = _strict_abstention(short)
    rep = citation_report(evidence or draft, items, abstained)
    answerable = bool(items) and bundle["answerability"].get("verdict") in ("answerable", "error")
    steps = check_steps(draft, {it.n for it in items})
    ev = Evidence(
        bundle["answerability"],
        bundle["edges"],
        [r["text"] for r in bundle["items"]],
        rep,
        rules,
        draft=draft,
        question=bundle.get("question", ""),
        records=bundle["items"],
        sanctions_hits=bundle.get("sanctions_hits") or (),
        **pack_settings(current_tenant()),
    )
    dec = decide(ev, "standard")
    fired = set(dec.triggered_rules)
    cited = set(rep.get("cited") or [])
    sources = {r.get("source") or r.get("url") for r in bundle["items"] if r.get("n") in cited} - {None}
    parts = {
        "citations_resolve": 40 if (rep.get("ok") and rep.get("all_citations_resolve") and cited) else 0,
        "correct_abstention": 40 if abstained and not answerable else (-40 if abstained and answerable else 0),
        "grounded_steps": 15
        if steps["contract"] == "strict" and not steps["ungrounded_steps"]
        else (-15 if steps["ungrounded_steps"] else 0),
        "two_sources": 10 if len(sources) >= 2 else 0,
        "no_unsupported_figure": -20 if "POL-012" in fired else 0,
        "no_superseded_claim": -20 if "POL-014" in fired else 0,
        "no_broken_citation": -40 if "POL-006" in fired and not abstained else 0,
    }
    if abstained and not answerable:  # a correct abstention needs no citations or steps
        parts.update(citations_resolve=0, grounded_steps=0, two_sources=0)
    return {
        "score": max(0, min(100, sum(parts.values()) + 20)),
        "parts": parts,
        "rules_fired": sorted(fired),
        "abstained": abstained,
        "numbers": sorted(set(_NUM.findall(evidence or draft))),
    }


def contrast(winner: dict[str, Any], others: list[dict[str, Any]]) -> list[str]:
    """What the winning draft did that the others did not, as short lines the host composes from."""
    notes = []
    for part, value in winner["parts"].items():
        worse = [o for o in others if o["parts"].get(part, 0) < value]
        if worse and value > 0:
            notes.append(f"winner earned '{part}' (+{value}); {len(worse)} other draft(s) did not")
    for o in others:
        for rule in o["rules_fired"]:
            if rule not in winner["rules_fired"]:
                notes.append(f"a losing draft fired {rule}; the winner avoided it")
    return list(dict.fromkeys(notes))[:12]


def record_win(question: str, candidate: str, path: Path | None = None) -> None:
    p = path or LIBRARY_PATH
    lib = _library(p)
    dom = lib.setdefault(domain_of(question), {"wins": {}, "runs": 0})
    dom["runs"] += 1
    dom["wins"][candidate] = dom["wins"].get(candidate, 0) + 1
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(lib, indent=1, sort_keys=True), encoding="utf-8")
    tmp.replace(p)  # atomic: a hard stop leaves the old library, never a torn one


def new_session_id() -> str:
    return "rf_" + secrets.token_hex(8)
