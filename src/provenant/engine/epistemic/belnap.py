"""Belnap 4-valued epistemic state, byte-span verification, and temporal supersession resolution."""

from __future__ import annotations

import hashlib
import re
from collections import defaultdict
from collections.abc import Sequence
from datetime import date
from enum import StrEnum
from typing import Any

from pydantic import BaseModel, Field


class BelnapState(StrEnum):
    TRUE = "TRUE"
    FALSE = "FALSE"
    UNKNOWN = "UNKNOWN"
    CONTRADICTED = "CONTRADICTED"


class EvidenceSpan(BaseModel):
    doc_id: str = ""
    source_name: str = ""
    effective_date: date | None = None
    authority_rank: int = 1
    quote_span: str = ""
    char_start: int | None = None
    char_end: int | None = None
    graph_path_edges: list[dict[str, Any]] = Field(default_factory=list)


class FactClaim(BaseModel):
    entity_id: str
    predicate: str
    value: Any = None
    polarity: bool | None = None
    doc_id: str = ""
    source_name: str = ""
    effective_date: date | None = None
    authority_rank: int = 1
    quote_span: str = ""
    char_start: int | None = None
    char_end: int | None = None
    span_verified: bool = True
    graph_path_edges: list[dict[str, Any]] = Field(default_factory=list)

    def to_span(self) -> EvidenceSpan:
        return EvidenceSpan(
            doc_id=self.doc_id,
            source_name=self.source_name,
            effective_date=self.effective_date,
            authority_rank=self.authority_rank,
            quote_span=self.quote_span,
            char_start=self.char_start,
            char_end=self.char_end,
            graph_path_edges=list(self.graph_path_edges),
        )


def _norm_val(val: Any) -> str:
    if isinstance(val, bool):
        return "true" if val else "false"
    return re.sub(r"\s+", " ", str(val if val is not None else "")).strip().lower()


def claim_idempotency_key(
    *,
    entity_id: str,
    doc_id: str,
    char_start: int | None,
    char_end: int | None,
    predicate: str,
    value: Any,
    polarity: bool | None = None,
) -> str:
    """Deterministic idempotency key for crash-safe, duplicate-free ingestion."""
    raw = "|".join([
        entity_id.strip().lower(),
        doc_id.strip(),
        str(char_start if char_start is not None else ""),
        str(char_end if char_end is not None else ""),
        predicate.strip().lower(),
        _norm_val(polarity if value is None else value),
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


def verify_claim_span(doc_text: str, char_start: int | None, char_end: int | None, exact_quote: str) -> bool:
    """Verify exact_quote matches doc_text[char_start:char_end] before allowing any LLM claim into the graph."""
    if not exact_quote or char_start is None or char_end is None:
        return False
    if char_start < 0 or char_end <= char_start or char_end > len(doc_text):
        return False
    return doc_text[char_start:char_end] == exact_quote


class TemporalResolution(BaseModel):
    epistemic: dict[str, str] = Field(default_factory=dict)
    facts: dict[str, Any] = Field(default_factory=dict)
    spans_by_predicate: dict[str, list[EvidenceSpan]] = Field(default_factory=dict)
    contradicted_predicates: dict[str, list[EvidenceSpan]] = Field(default_factory=dict)
    reversals: dict[str, list[EvidenceSpan]] = Field(default_factory=dict)
    stale_predicates: dict[str, int] = Field(default_factory=dict)
    unanchored_claims: list[EvidenceSpan] = Field(default_factory=list)
    contradicted_fact_count: int = 0
    temporal_polarity_reversal_count: int = 0
    stale_critical_or_high_fact_count: int = 0
    unanchored_claim_count: int = 0


def _effective_polarity(c: FactClaim) -> bool | None:
    if c.polarity is not None:
        return c.polarity
    if isinstance(c.value, bool):
        return c.value
    return None


def resolve_temporal_supersession(
    claims: Sequence[FactClaim],
    as_of: date | None = None,
    freshness_sla_days: int = 180,
    predicate_slas: dict[str, int] | None = None,
) -> TemporalResolution:
    """Rank anchored claims by (effective_date, authority_rank), detect reversals, contradictions, and staleness."""
    today = as_of or date.today()
    res = TemporalResolution()
    grouped: dict[str, list[FactClaim]] = defaultdict(list)

    for c in claims:
        if not c.span_verified or not c.doc_id.strip() or not c.quote_span.strip():
            res.unanchored_claim_count += 1
            res.unanchored_claims.append(c.to_span())
            continue
        grouped[c.predicate].append(c)

    for pred, items in grouped.items():
        ordered = sorted(
            items,
            key=lambda x: (x.effective_date or date.min, x.authority_rank),
        )
        res.spans_by_predicate[pred] = [c.to_span() for c in ordered]

        latest = ordered[-1]
        latest_date = latest.effective_date or date.min
        sla = (predicate_slas or {}).get(pred, freshness_sla_days)

        # Competing active claims on the same date, within 7d when both rank >= 6.
        active = [
            c
            for c in ordered
            if (c.effective_date or date.min) == latest_date
            or (
                c.effective_date is not None
                and latest.effective_date is not None
                and abs((latest.effective_date - c.effective_date).days) <= 7
                and c.authority_rank >= 6
                and latest.authority_rank >= 6
            )
        ]
        active_pols = {p for c in active if (p := _effective_polarity(c)) is not None}
        active_vals = {
            _norm_val(c.value)
            for c in active
            if c.value is not None and not isinstance(c.value, bool) and c.authority_rank >= 6
        }
        if len(active_pols) > 1 or (len(active_vals) > 1 and len(active) >= 2):
            res.epistemic[pred] = BelnapState.CONTRADICTED.value
            res.contradicted_fact_count += 1
            res.contradicted_predicates[pred] = [c.to_span() for c in active]
            continue

        # Detect temporal polarity reversal (older anchored claim flipped by a newer >= authority claim).
        pol_seq = [(c, _effective_polarity(c)) for c in ordered if _effective_polarity(c) is not None]
        if len(pol_seq) >= 2:
            for prev_c, prev_p in pol_seq[:-1]:
                curr_c, curr_p = pol_seq[-1]
                prev_d = prev_c.effective_date or date.min
                curr_d = curr_c.effective_date or date.min
                if prev_p != curr_p and curr_d > prev_d and curr_c.authority_rank >= prev_c.authority_rank:
                    res.temporal_polarity_reversal_count += 1
                    res.reversals[pred] = [prev_c.to_span(), curr_c.to_span()]
                    break

        # Freshness decay check.
        if latest.effective_date is not None and (today - latest.effective_date).days > sla:
            age = (today - latest.effective_date).days
            res.epistemic[pred] = BelnapState.UNKNOWN.value
            res.stale_predicates[pred] = age
            res.stale_critical_or_high_fact_count += 1
            if latest.value is not None:
                res.facts[pred] = latest.value
            continue

        pol = _effective_polarity(latest)
        if pol is True:
            res.epistemic[pred] = BelnapState.TRUE.value
        elif pol is False:
            res.epistemic[pred] = BelnapState.FALSE.value
        elif latest.value is not None:
            res.epistemic[pred] = BelnapState.TRUE.value
        else:
            res.epistemic[pred] = BelnapState.UNKNOWN.value

        if latest.value is not None:
            res.facts[pred] = latest.value

    return res
