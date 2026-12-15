"""Shared types and helpers for the governance engine and its policy packs. Imports nothing from governance."""

from __future__ import annotations

import re
from collections.abc import Callable, Sequence
from dataclasses import dataclass, field
from datetime import date
from typing import Any, Literal

Tier = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
TIER_RANK = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
OWNERSHIP_RELS = frozenset({"OWNS", "CONTROLS"})
_CITE_MARK = re.compile(r"\[\d+\]")
_NUM = re.compile(r"(?<![\w.])[$€£]?\d[\d,]*(?:\.\d+)?")


@dataclass(frozen=True)
class Trigger:
    rule_id: str
    severity: Tier
    reason: str
    pack: str = "core"


@dataclass(frozen=True)
class Rule:
    rule_id: str
    title: str
    severity: Tier
    relations: frozenset[str]
    keywords: tuple[str, ...]
    any_superseded: bool = False
    pack: str = "custom"
    framework: str = "Tenant policy upload"
    citation: str = "uploaded policy file"
    basis: str = "structure + text"  # what the rule looks at, shown by list_packs()
    # Pack rules: check(evidence, triggers so far) -> reason or None. needs_prior rules run after all others.
    check: Callable[[Evidence, list[Trigger]], str | None] | None = field(default=None, compare=False)
    needs_prior: bool = False
    url: str = ""  # official text the citation was read from
    draft_keywords: tuple[str, ...] = ()
    regex: str = ""


@dataclass(frozen=True)
class Pack:
    pack_id: str
    title: str
    framework: str
    citation: str
    rules: tuple[Rule, ...]
    default_on: bool = True  # off-by-default packs run only when a tenant enables them


def pack_rule(pack: str, rid: str, title: str, sev: Tier, fw: str, cite: str, url: str, basis: str, check: Any,
              **kw: Any) -> Rule:  # fmt: skip
    return Rule(rid, title, sev, frozenset(), (), False, pack, fw, cite, basis, check, url=url, **kw)


@dataclass
class Evidence:
    """What the engine looks at. Built from a retrieval; never from model prose.

    The draft is the only model text the engine reads, and only to ESCALATE (unsupported figures, personal data,
    MNPI language); nothing in a draft can lower a tier or clear a rule.
    """

    answerability: dict[str, Any] | None = None  # check_answerable report (verdict, missing, hub_only)
    edges: list[dict[str, Any]] = field(default_factory=list)  # graph_trace edges: rel, current, event_time
    texts: list[str] = field(default_factory=list)  # evidence record texts
    citations: dict[str, Any] | None = None  # check_citations report, None before synthesis
    custom_rules: tuple[Rule, ...] = ()
    # --- policy-pack inputs; every default keeps existing callers' behaviour unchanged ---
    draft: str = ""  # host draft answer (verify_and_commit only)
    question: str = ""
    records: Sequence[dict[str, Any]] = ()  # bundle records: n, text, source, url, published_at
    sanctions_hits: Sequence[dict[str, Any]] = ()  # screening.screen() results, or bare match rows
    critical_vendors: tuple[str, ...] = ()  # tenant's critical third parties (OCC 2023-17)
    packs: frozenset[str] | None = None  # enabled pack ids; None = the default-on packs
    as_of: str = ""  # ISO date the answer is "as of" (today unless the caller time-travels)
    ownership: Sequence[dict[str, Any]] = ()  # stakes: {"owner", "owned", "pct" (0-100)}
    ict_providers: tuple[str, ...] = ()  # tenant's DORA Art. 28(3) register of ICT third-party providers
    audience: str = "internal"  # "internal" | "client" | "public": where the answer will be published
    accountable_owner: str = ""  # named person accountable for this tenant's decisions (SMCR / editorial owner)


def kw_hit(keywords: tuple[str, ...], blob: str) -> str | None:
    for kw in keywords:
        if re.search(r"\b" + re.escape(kw), blob):
            return kw
    return None


def norm_num(tok: str) -> str:
    s = tok.lstrip("$€£").replace(",", "")
    if "." in s:
        s = s.rstrip("0").rstrip(".")
    return s.lstrip("0") or "0"


def numbers(text: str) -> set[str]:
    return {norm_num(m) for m in _NUM.findall(_CITE_MARK.sub(" ", text))}


def cited_records(ev: Evidence) -> list[dict[str, Any]]:
    """Records the draft cites; every record when the citation report lists none."""
    cited = set((ev.citations or {}).get("cited") or ())
    return [r for r in ev.records if not cited or r.get("n") in cited]


def record_text(r: dict[str, Any]) -> str:
    return f"{r.get('text') or ''} {r.get('published_at') or ''}"


def all_texts(ev: Evidence) -> tuple[str, ...]:
    return (*ev.texts, *(record_text(r) for r in ev.records))


def iso_date(value: Any) -> date | None:
    try:
        return date.fromisoformat(str(value or "")[:10])
    except ValueError:
        return None


def has_name(name: str, blob: str) -> bool:
    return len(name) >= 3 and re.search(r"\b" + re.escape(name.lower()) + r"\b", blob) is not None


def prior_high(prior: list[Trigger]) -> bool:
    return any(TIER_RANK[t.severity] >= TIER_RANK["HIGH"] for t in prior)
