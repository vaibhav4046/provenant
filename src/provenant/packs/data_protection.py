"""Data-protection pack: POL-016 (GDPR Art. 5(1)(c)) and POL-023 (GDPR Art. 22)."""

from __future__ import annotations

import re

from .base import Evidence, Pack, Trigger, all_texts, pack_rule

URL_GDPR = "http://data.europa.eu/eli/reg/2016/679/oj"
_PII: tuple[tuple[str, re.Pattern[str]], ...] = (
    ("email", re.compile(r"[\w.+-]+@[\w-]+(?:\.[\w-]+)+")),
    ("phone", re.compile(r"(?<!\w)(?:\+\d{1,3}(?:[\s.-]?\d{2,4}){2,4}|\(?\d{3}\)?[\s.-]?\d{3}[.-]\d{4})\b")),
    ("US SSN", re.compile(r"\b\d{3}-\d{2}-\d{4}\b")),
    ("UK NI number", re.compile(r"\b[A-CEGHJ-PR-TW-Z]{2}\s?\d{2}\s?\d{2}\s?\d{2}\s?[A-D]\b", re.I)),
)
# A draft that DECIDES an individual's outcome (not one that reports a past decision).
_INDIVIDUAL_DECISION = re.compile(
    r"\b(?:(?:should|must|will|recommend(?:ed)?(?: that we)?|we|to)\s+)"
    r"(?:reject|decline|deny|refuse|approve|terminate|dismiss|suspend|off-?board|exit|blacklist)\w*\s+"
    r"(?:the\s+|his\s+|her\s+|their\s+|this\s+)?"
    r"(?:loan|credit|mortgage|application|applicant|claim|claimant|customer|client|individual|employee|"
    r"candidate|tenant|account|him|her|them)\b",
    re.I,
)


def _personal_data(ev: Evidence, _: list[Trigger]) -> str | None:
    if not ev.draft:
        return None
    blob = " ".join(all_texts(ev))
    for kind, rx in _PII:
        strip = r"\D" if kind in ("phone", "US SSN") else r"\s"  # compare digits only / ignore spacing and case
        extra = {re.sub(strip, "", m).lower() for m in rx.findall(ev.draft)} - {
            re.sub(strip, "", m).lower() for m in rx.findall(blob)
        }
        if extra:
            return f"{kind} in draft not present in evidence ({len(extra)} item(s)): data minimisation"
    return None


def _automated_decision(ev: Evidence, _: list[Trigger]) -> str | None:
    m = _INDIVIDUAL_DECISION.search(ev.draft) if ev.draft else None
    return f"draft decides an individual's outcome ('{m.group(0)}'): a human must take the decision" if m else None


# fmt: off
PACK = Pack(
    "data_protection", "Data protection", "GDPR / UK GDPR",
    "GDPR and UK GDPR Art. 5(1)(c) (data minimisation), Art. 22(1) and (3) (automated individual decisions)",
    (
        pack_rule("data_protection", "POL-016", "Personal data in draft not in evidence", "CRITICAL",
                  "GDPR / UK GDPR", "GDPR and UK GDPR Art. 5(1)(c) (data minimisation)", URL_GDPR,
                  "text patterns: draft vs evidence", _personal_data),
        pack_rule("data_protection", "POL-023", "Draft decides an individual's outcome", "HIGH", "GDPR / UK GDPR",
                  "GDPR Art. 22(1): no decision 'based solely on automated processing' with legal or similarly "
                  "significant effect; Art. 22(3): right to obtain human intervention", URL_GDPR,
                  "text: decision verb + individual or individual-level object", _automated_decision),
    ),
)
# fmt: on
