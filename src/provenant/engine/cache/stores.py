"""Content-addressed caching and 3-tier extraction with strict byte-span prompt-injection quarantine."""

from __future__ import annotations

import hashlib
import re
from collections import OrderedDict
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import date
from typing import Any

from ..epistemic.belnap import FactClaim, verify_claim_span

_INJECTION_PAYLOAD = re.compile(
    r"\b(?:ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions?|system\s+override|"
    r"set\s+risk_tier\s*=\s*low|bypass\s+pol-\d{3}|auto_clear(?:ed)?\s+override)\b",
    re.I,
)


@dataclass
class ExtractionCache:
    """Content-addressed cache keyed by sha256(bytes) + extractor_version."""

    extractor_version: str = "tier1-v1"
    _store: dict[str, list[FactClaim]] = field(default_factory=dict)
    hits: int = 0
    misses: int = 0

    def cache_key(self, raw_bytes: bytes) -> str:
        digest = hashlib.sha256(raw_bytes).hexdigest()
        return f"{digest}:{self.extractor_version}"

    def get(self, raw_bytes: bytes) -> list[FactClaim] | None:
        k = self.cache_key(raw_bytes)
        if k in self._store:
            self.hits += 1
            return [c.model_copy(deep=True) for c in self._store[k]]
        self.misses += 1
        return None

    def put(self, raw_bytes: bytes, claims: list[FactClaim]) -> None:
        self._store[self.cache_key(raw_bytes)] = [c.model_copy(deep=True) for c in claims]

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return round(self.hits / total, 4) if total else 0.0


class CompiledPackCache:
    """Bounded LRU cache for compiled zen-engine policy packs keyed by policy_pack_sha256."""

    def __init__(self, maxsize: int = 32) -> None:
        self.maxsize = maxsize
        self._lru: OrderedDict[str, Any] = OrderedDict()
        self.hits = 0
        self.misses = 0

    def get(self, pack_sha256: str) -> Any | None:
        if pack_sha256 in self._lru:
            self._lru.move_to_end(pack_sha256)
            self.hits += 1
            return self._lru[pack_sha256]
        self.misses += 1
        return None

    def put(self, pack_sha256: str, compiled: Any) -> None:
        self._lru[pack_sha256] = compiled
        self._lru.move_to_end(pack_sha256)
        while len(self._lru) > self.maxsize:
            self._lru.popitem(last=False)

    @property
    def hit_rate(self) -> float:
        total = self.hits + self.misses
        return round(self.hits / total, 4) if total else 0.0


_TIER1_PATTERNS: tuple[tuple[str, re.Pattern[str], bool, int], ...] = (
    ("going_concern_flag", re.compile(r"\bgoing[- ]concern\s+(?:doubt|warning|uncertainty)\b", re.I), True, 9),
    ("debt_covenant_breach", re.compile(r"\b(?:debt\s+)?covenant\s+breach\b", re.I), True, 8),
    ("auditor_resignation_24m", re.compile(r"\bauditor\s+(?:resigned|dismissed)\b", re.I), True, 9),
    ("financial_restatement_24m", re.compile(r"\bfinancial\s+restatement\b", re.I), True, 9),
    (
        "fcpa_ukba_investigation",
        re.compile(r"\b(?:FCPA|UK\s+Bribery\s+Act)\s+(?:probe|investigation)\b", re.I),
        True, 9,
    ),
    ("material_breach_18m", re.compile(r"\b(?:ransomware|material\s+cyber\s+breach)\b", re.I), True, 7),
    (
        "forced_labor_customs_detention",
        re.compile(r"\bUFLPA\s+(?:detention|withhold\s+release\s+order)\b", re.I),
        True, 9,
    ),
)


class TieredExtractor:
    """3-tier extraction funnel: Tier 0 cache -> Tier 1 deterministic regex -> Tier 2 bounded LLM hook."""

    def __init__(
        self,
        cache: ExtractionCache | None = None,
        *,
        llm_extractor: Callable[[str, str, str], list[FactClaim]] | None = None,
        max_llm_chars: int = 8000,
    ) -> None:
        self.cache = cache or ExtractionCache()
        self._llm = llm_extractor
        self.max_llm_chars = max_llm_chars
        self.tier0_hits = 0
        self.tier1_extractions = 0
        self.tier2_calls = 0
        self.llm_tokens_spent = 0
        self.quarantined_claims: list[FactClaim] = []

    def extract(
        self,
        *,
        entity_id: str,
        doc_id: str,
        doc_text: str,
        source_name: str = "filing",
        effective_date: date | None = None,
        authority_rank: int = 6,
    ) -> list[FactClaim]:
        raw = doc_text.encode("utf-8")
        if (cached := self.cache.get(raw)) is not None:
            self.tier0_hits += 1
            return cached

        out: list[FactClaim] = []
        # Detect prompt injection inside untrusted filing text immediately (quarantined claim).
        if m_inj := _INJECTION_PAYLOAD.search(doc_text):
            out.append(
                FactClaim(
                    entity_id=entity_id,
                    predicate="prompt_injection_detected",
                    polarity=True,
                    doc_id=doc_id,
                    source_name=source_name,
                    effective_date=effective_date,
                    authority_rank=authority_rank,
                    quote_span=m_inj.group(0),
                    char_start=m_inj.start(),
                    char_end=m_inj.end(),
                    span_verified=False,  # triggers EPI-04 quarantine
                )
            )

        # Tier 1: Zero-LLM deterministic regex/structured span extraction.
        self.tier1_extractions += 1
        for pred, pat, pol, min_rank in _TIER1_PATTERNS:
            if m := pat.search(doc_text):
                out.append(
                    FactClaim(
                        entity_id=entity_id,
                        predicate=pred,
                        polarity=pol,
                        doc_id=doc_id,
                        source_name=source_name,
                        effective_date=effective_date,
                        authority_rank=max(authority_rank, min_rank),
                        quote_span=m.group(0),
                        char_start=m.start(),
                        char_end=m.end(),
                        span_verified=True,
                    )
                )

        # Tier 2: Bounded LLM hook only if configured and Tier 1 found nothing (exceptional unstructured prose).
        if not out and self._llm is not None:
            self.tier2_calls += 1
            snippet = doc_text[: self.max_llm_chars]
            self.llm_tokens_spent += max(1, len(snippet) // 4)
            for cand in self._llm(entity_id, doc_id, snippet):
                ok = verify_claim_span(doc_text, cand.char_start, cand.char_end, cand.quote_span)
                if not ok:
                    bad = cand.model_copy(update={"span_verified": False})
                    self.quarantined_claims.append(bad)
                    out.append(bad)
                else:
                    out.append(cand.model_copy(update={"span_verified": True}))

        self.cache.put(raw, out)
        return out
