"""AI-output packs: model_risk (POL-012..015) and ai_transparency (POL-024, POL-026).

Note: SR 26-2 (17 Apr 2026) footnote 3 puts generative and agentic AI OUT of its scope, so these rules cite FINRA,
NIST AI RMF and the EU AI Act for LLM drafts, and cite SR 26-2 only for its general principles.
"""

from __future__ import annotations

import re
from typing import Any
from urllib.parse import urlparse

from .base import (
    Evidence,
    Pack,
    Trigger,
    cited_records,
    has_name,
    iso_date,
    numbers,
    pack_rule,
    prior_high,
    record_text,
)

STALE_EVIDENCE_DAYS = 30
CORROBORATION_SHARE = 0.5  # an uncited record supports the claim if it holds half of the answer's key words
_PRESENT = re.compile(r"\b(now|current|currently|latest|today)\b", re.I)
_ANSWER_LINE = re.compile(r"^\s*answer\s*:\s*(.+)$", re.I | re.M)
_WORD = re.compile(r"[a-z][a-z'-]{3,}")
_STOP = frozenset(
    {"that", "this", "with", "from", "have", "been", "were", "will", "would", "there", "their", "they", "them",
     "which", "what", "when", "where", "about", "into", "over", "also", "than", "then", "said", "says", "answer",
     "evidence"}
)  # fmt: skip
_AI_DISCLOSURE = re.compile(
    r"\b(ai[- ]generated|generated (by|with|using) (an? )?(ai|artificial intelligence)|artificially generated|"
    r"machine[- ]generated|drafted (by|with) (an? )?ai)\b",
    re.I,
)
URL_FINRA = "https://finra.org/rules-guidance/guidance/reports/2026-finra-annual-regulatory-oversight-report/gen-ai"
URL_SR = "https://www.federalreserve.gov/supervisionreg/srletters/SR2602a1.pdf"
URL_NIST = "https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-1.pdf"
URL_AIA = "http://data.europa.eu/eli/reg/2024/1689/oj"
_FINRA = "FINRA 2026 Annual Regulatory Oversight Report, GenAI section (hallucinations, inaccurate data)"


def _support_text(ev: Evidence) -> str:
    return " ".join(record_text(r) for r in cited_records(ev)) if ev.records else " ".join(ev.texts)


def _unsupported_figures(ev: Evidence, _: list[Trigger]) -> str | None:
    if not ev.draft:
        return None
    missing = sorted(numbers(ev.draft) - numbers(_support_text(ev)))
    return f"unsupported figure(s) {', '.join(missing[:5])}: not in any cited record" if missing else None


def _stale_evidence(ev: Evidence, _: list[Trigger]) -> str | None:
    if not _PRESENT.search(ev.question) or not (ev.citations or {}).get("cited"):
        return None
    newest = max((d for r in ev.records if (d := iso_date(r.get("published_at")))), default=None)
    cited = max((d for r in cited_records(ev) if (d := iso_date(r.get("published_at")))), default=None)
    if newest is None or cited is None or (newest - cited).days <= STALE_EVIDENCE_DAYS:
        return None
    return (
        f"present-tense question, but newest cited record ({cited}) is {(newest - cited).days} days older than {newest}"
    )


def _superseded_asserted(ev: Evidence, _: list[Trigger]) -> str | None:
    d = ev.draft.lower()
    for old in (e for e in ev.edges if not e.get("current", True)):
        if not has_name(str(old.get("dst") or ""), d):
            continue
        succ = [
            str(e.get("dst") or "")
            for e in ev.edges
            if e.get("current", True) and e.get("src") == old.get("src") and e.get("rel") == old.get("rel")
        ]
        if not any(has_name(s, d) for s in succ if s != old.get("dst")):
            return f"draft asserts superseded fact {old.get('src')} {old.get('rel')} {old.get('dst')}"
    return None


def publisher(r: dict[str, Any]) -> str:
    """One key per publisher: the record's source name, else its URL host. Unknown publishers share one key."""
    src = str(r.get("source") or "").strip().lower()
    if src and src not in {"(unknown source)", "unknown"}:
        return src
    return urlparse(str(r.get("url") or "")).netloc.lower().removeprefix("www.") or "unknown publisher"


def _claim_words(draft: str) -> set[str]:
    m = _ANSWER_LINE.search(draft)
    line = m.group(1) if m else next((x for x in draft.splitlines() if x.strip()), "")
    return {w for w in _WORD.findall(re.sub(r"\[\d+\]", " ", line).lower()) if w not in _STOP}


def _corroborates(r: dict[str, Any], words: set[str]) -> bool:
    text = str(r.get("text") or "").lower()
    return bool(words) and sum(has_name(w, text) for w in words) >= CORROBORATION_SHARE * len(words)


def _single_source(ev: Evidence, prior: list[Trigger]) -> str | None:
    """HIGH/CRITICAL claim whose cited records share one publisher AND no other publisher in the bundle backs it."""
    if not ev.draft or not ev.records or not prior_high(prior):
        return None
    pubs = {publisher(r) for r in cited_records(ev)}
    if len(pubs) != 1:
        return None
    words = _claim_words(ev.draft)
    if any(publisher(r) not in pubs and _corroborates(r, words) for r in ev.records):
        return None
    return f"HIGH/CRITICAL conclusion rests on one publisher ({pubs.pop()}); no second publisher in the evidence"


def _undisclosed_public_text(ev: Evidence, _: list[Trigger]) -> str | None:
    if ev.audience.strip().lower() != "public" or not ev.draft or _AI_DISCLOSURE.search(ev.draft):
        return None
    if ev.accountable_owner.strip():  # Art. 50(4) exception: human review + a person with editorial responsibility
        return None
    return "public text without an 'AI-generated' disclosure and no named editorial owner"


def _untraceable(ev: Evidence, _: list[Trigger]) -> str | None:
    if not ev.draft:
        return None
    bad = [str(r.get("n")) for r in cited_records(ev) if not r.get("url") and not str(r.get("source") or "").strip()]
    return f"cited record(s) {', '.join(bad[:5])} have no source or URL: not traceable" if bad else None


# fmt: off
MODEL_RISK = Pack(
    "model_risk", "Model risk & AI output",
    "FINRA 2026 GenAI; NIST AI RMF 1.0; EU AI Act Art. 14; SR 26-2 general principles (GenAI out of its scope)",
    f"{_FINRA}; NIST AI 100-1 MEASURE 2.9; EU AI Act Art. 14 (human oversight); SR 26-2 footnote 3",
    (
        pack_rule("model_risk", "POL-012", "Unsupported figure in draft", "HIGH", "FINRA 2026 GenAI", _FINRA,
                  URL_FINRA, "data: draft numbers vs cited records", _unsupported_figures),
        pack_rule("model_risk", "POL-013", "Stale evidence for a present-tense question", "MEDIUM",
                  "FINRA 2026 GenAI", _FINRA + ": 'inaccurate client or market data'", URL_FINRA,
                  "data: record dates", _stale_evidence),
        pack_rule("model_risk", "POL-014", "Draft asserts a superseded fact", "HIGH", "NIST AI RMF 1.0; FINRA 2026",
                  "NIST AI 100-1 MEASURE 2.9 ('AI system output is interpreted within its context'); " + _FINRA,
                  URL_NIST, "structure: retired edge named in draft", _superseded_asserted),
        pack_rule("model_risk", "POL-015", "Single-publisher HIGH/CRITICAL conclusion", "HIGH",
                  "EU AI Act; SR 26-2 general principles",
                  "EU AI Act Art. 14 (human oversight); SR 26-2 Model Validation: 'supplementing model output with "
                  "complementary analysis and information'", URL_AIA,
                  "data: distinct publishers in cited and retrieved records", _single_source, needs_prior=True),
    ),
)
AI_TRANSPARENCY = Pack(
    "ai_transparency", "AI transparency & traceability", "EU AI Act, Regulation (EU) 2024/1689; NIST AI RMF 1.0",
    "EU AI Act Art. 12(2), Art. 50(4); NIST AI 100-1 MEASURE 2.8",
    (
        pack_rule("ai_transparency", "POL-024", "Public AI-generated text without disclosure", "MEDIUM",
                  "EU AI Act, Regulation (EU) 2024/1689",
                  "Art. 50(4) second subparagraph: disclose that text published to inform the public was "
                  "artificially generated, unless human review and a person holds editorial responsibility",
                  URL_AIA, "data + text: audience, disclosure phrase, editorial owner", _undisclosed_public_text),
        pack_rule("ai_transparency", "POL-026", "Cited evidence without provenance", "MEDIUM",
                  "EU AI Act; NIST AI RMF 1.0",
                  "EU AI Act Art. 12(2) (logging for traceability, high-risk systems); NIST AI 100-1 MEASURE 2.8 "
                  "(transparency and accountability)", URL_AIA, "data: record source / URL", _untraceable),
    ),
)
# fmt: on
