"""Conduct packs: market_conduct (POL-017, MAR), internal_control (POL-025, SOX 404), uk_smcr (POL-027, off by
default: a UK firm turns it on per tenant)."""

from __future__ import annotations

import re

from .base import Evidence, Pack, Trigger, kw_hit, pack_rule, prior_high

URL_MAR = "http://data.europa.eu/eli/reg/2014/596/oj"
URL_SOX = "https://www.law.cornell.edu/uscode/text/15/7262"
URL_COCON = "https://api-handbook.fca.org.uk/files/sourcebook/COCON.pdf"
_MNPI = (
    "not yet announced", "not been announced", "yet to be announced", "unannounced", "ahead of the announcement",
    "before the announcement", "insider", "inside information", "confidential", "non-public", "nonpublic",
    "not public", "leaked", "off the record", "embargoed",
)  # fmt: skip
_CONTROL_ASSURANCE = re.compile(
    r"\b(?:(?:internal )?controls?(?: over financial reporting)?|icfr)\s+(?:are|were|is|was|remains?|remained)\s+"
    r"(?:fully\s+|operating\s+)?(?:effective|effectively|adequate)\b"
    r"|\bno material weakness(?:es)?\b|\bcontrols? (?:operated|operate|operating) effectively\b",
    re.I,
)


def _mnpi(ev: Evidence, _: list[Trigger]) -> str | None:
    kw = kw_hit(_MNPI, ev.draft.lower()) if ev.draft else None
    return f"draft implies non-public information ('{kw}')" if kw else None


def _control_assurance(ev: Evidence, _: list[Trigger]) -> str | None:
    m = _CONTROL_ASSURANCE.search(ev.draft) if ev.draft else None
    return f"draft gives control assurance ('{m.group(0)}'): management assesses, the auditor attests" if m else None


def _no_accountable_owner(ev: Evidence, prior: list[Trigger]) -> str | None:
    if ev.accountable_owner.strip() or not prior_high(prior):
        return None
    return "HIGH/CRITICAL finding, but no named accountable person is configured for this tenant"


# fmt: off
MARKET_CONDUCT = Pack(
    "market_conduct", "Market conduct (MNPI)", "EU / UK Market Abuse Regulation",
    "Regulation (EU) No 596/2014 (MAR) Art. 7 (inside information), Art. 14 (insider dealing, unlawful disclosure)",
    (
        pack_rule("market_conduct", "POL-017", "Draft implies material non-public information", "HIGH",
                  "EU / UK MAR", "MAR Art. 7 and Art. 14", URL_MAR, "text: draft language", _mnpi),
    ),
)
INTERNAL_CONTROL = Pack(
    "internal_control", "Internal control over financial reporting", "Sarbanes-Oxley Act s.404",
    "15 U.S.C. 7262(a)(2) (management assessment), 7262(b) (auditor attestation)",
    (
        pack_rule("internal_control", "POL-025", "Draft asserts control effectiveness", "HIGH",
                  "Sarbanes-Oxley Act s.404",
                  "15 U.S.C. 7262(a)(2): management's 'assessment ... of the effectiveness of the internal control "
                  "structure'; 7262(b): the audit firm 'shall attest to, and report on' it", URL_SOX,
                  "text: assurance wording in draft", _control_assurance),
    ),
)
UK_SMCR = Pack(
    "uk_smcr", "UK Senior Managers & Certification Regime", "FCA Handbook COCON",
    "COCON 2.2.1R SC1; COCON 4.2 guidance on SC1 (clear assignment to an individual)",
    (
        pack_rule("uk_smcr", "POL-027", "No named accountable person for a HIGH/CRITICAL finding", "HIGH",
                  "FCA Handbook COCON",
                  "COCON 2.2.1R SC1: 'take reasonable steps to ensure that the business ... is controlled "
                  "effectively'; COCON 4.2 guidance: each area 'clearly assigned to a particular individual'",
                  URL_COCON, "data: tenant accountable_owner", _no_accountable_owner, needs_prior=True),
    ),
    default_on=False,
)
# fmt: on
