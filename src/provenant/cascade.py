"""Compute tiers and the bounded tool loop (papers: scaling laws, Chinchilla, ReAct, constitutional AI).

Provenant itself never spends LLM tokens; the tier says how much work the HOST AI is asked to do.
"""

from __future__ import annotations

import os
import re
from typing import Any

T0, T1, T2, T3 = "T0_ZERO_TOKEN", "T1_SINGLE_PASS", "T2_CHALLENGER", "T3_HUMAN"
MAX_REVISIONS = 1  # one challenger-driven rewrite per bundle; a further rewrite halts for a human
# Graph calls slower than this fail closed (POL-006). Measured on HydraDB 0.5.0 in WSL: 17-39 s cold per question,
# so 10 s (the spec's first target) rejected real questions. Tune per deployment.
QUERY_TIMEOUT_S = float(os.environ.get("PROVENANT_QUERY_TIMEOUT_S", "60"))
_RISKY = {"MEDIUM", "HIGH", "CRITICAL"}
_CITE = re.compile(r"\[(\d+)\]")
_POL = re.compile(r"\bPOL-\d{3}\b")


MAX_SUBQUESTIONS = 4
_SPLIT = re.compile(r"(?<=\?)\s+|;\s+|\s+(?:and also|as well as|additionally|also,)\s+|\n+\s*(?:\d+[.)]|[-*])\s+", re.I)


def decompose(question: str) -> list[str]:
    """Split a compound analyst request into independent sub-questions (deterministic, 0 tokens).

    Only explicit boundaries split (a second question mark, ';', 'and also', a numbered list). A single question is
    returned unchanged; parts shorter than 3 words are glued back so we never ask the graph a fragment.
    """
    parts: list[str] = []
    for chunk in _SPLIT.split(question.strip()):
        chunk = (chunk or "").strip(" ,.;")
        if not chunk:
            continue
        if parts and len(chunk.split()) < 3:
            parts[-1] = f"{parts[-1]} {chunk}"
        else:
            parts.append(chunk)
    return parts[:MAX_SUBQUESTIONS] if len(parts) > 1 else [question.strip()]


def interleave(groups: list[list[Any]]) -> list[Any]:
    """Round-robin merge so every sub-question keeps its best evidence inside the token budget."""
    out, i = [], 0
    while any(i < len(g) for g in groups):
        out += [g[i] for g in groups if i < len(g)]
        i += 1
    return out


def prep_tier(answerable: bool, cache_hit: bool) -> str:
    """Tier of a prepare_evidence call: abstain or cache hit costs nobody a token."""
    return T0 if (not answerable or cache_hit) else T1


def commit_tier(decision: dict[str, Any], superseded_edges: int, revisions: int) -> str:
    action, risk = decision.get("action"), decision.get("risk_tier", "LOW")
    if action == "ABSTAIN":
        return T0
    if action == "HUMAN_APPROVAL_REQUIRED" and revisions >= MAX_REVISIONS:
        return T3
    if risk in _RISKY or superseded_edges > 0 or action == "HUMAN_APPROVAL_REQUIRED":
        return T2 if revisions < MAX_REVISIONS else T3
    return T1


def challenge_prompt(question: str, triggered: list[str]) -> str:
    rules = ", ".join(triggered) or "none"
    return (
        "Challenger pass (one round). Re-read the numbered records and your draft for: "
        f"'{question[:300]}'. Triggered rules: {rules}. List objections, one per line, each citing a record [n] "
        "or a rule POL-xxx; objections without one are discarded. Then submit ONE revised draft with "
        "provenant_verify_and_commit(bundle_id, revised_draft, challenger_objections)."
    )


def filter_objections(text: str, valid_ids: set[int], known_rules: set[str]) -> list[str]:
    """Keep only objections that cite a record that exists or a rule that exists."""
    kept = []
    for line in (text or "").splitlines():
        line = line.strip(" -*\t")
        if not line:
            continue
        cites = {int(n) for n in _CITE.findall(line)} & valid_ids
        rules = set(_POL.findall(line)) & known_rules
        if cites or rules:
            kept.append(line[:400])
    return kept[:20]


if __name__ == "__main__":
    assert prep_tier(False, False) == T0 and prep_tier(True, True) == T0 and prep_tier(True, False) == T1
    assert commit_tier({"action": "AUTO_CLEARED", "risk_tier": "LOW"}, 0, 0) == T1
    assert commit_tier({"action": "AUTO_CLEARED", "risk_tier": "LOW"}, 2, 0) == T2
    assert commit_tier({"action": "HUMAN_APPROVAL_REQUIRED", "risk_tier": "HIGH"}, 0, 1) == T3
    kept = filter_objections(
        "- misses the 2023 change [2]\n- vibes are off\n- breaks POL-005\n- POL-999", {1, 2}, {"POL-005"}
    )
    assert kept == ["misses the 2023 change [2]", "breaks POL-005"], kept
    assert decompose("Who is the CEO of Acme?") == ["Who is the CEO of Acme?"]
    assert decompose("Who runs Acme? Was Beta sued in 2023?") == ["Who runs Acme?", "Was Beta sued in 2023?"]
    assert len(decompose("Check Acme for lawsuits; and list its subsidiaries and owners")) == 2
    assert interleave([[1, 2, 3], ["a"]]) == [1, "a", 2, 3]
    print("ok")
