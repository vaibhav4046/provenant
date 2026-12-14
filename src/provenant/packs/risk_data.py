"""Risk-data quality pack (BCBS 239): POL-019 accuracy/integrity, POL-020 timeliness."""

from __future__ import annotations

import re

from ..schema import FUNCTIONAL_RELATIONS
from .base import Evidence, Pack, Trigger, iso_date, pack_rule

URL_BCBS = "https://www.bis.org/publ/bcbs239.pdf"
BUNDLE_STALE_DAYS = 90
# Single-valued facts: one current target per source. PUBLISHED is excluded (a publisher has many articles).
SINGLE_VALUED = frozenset(FUNCTIONAL_RELATIONS) - {"PUBLISHED"}
_PRESENT = re.compile(r"\b(now|current|currently|latest|today)\b", re.I)


def _conflicting_values(ev: Evidence, _: list[Trigger]) -> str | None:
    seen: dict[tuple[str, str], str] = {}
    for e in ev.edges:
        rel = str(e.get("rel", "")).upper()
        if rel not in SINGLE_VALUED or not e.get("current", True):
            continue
        key, dst = (str(e.get("src")), rel), str(e.get("dst"))
        if key in seen and seen[key] != dst:
            return f"two current values for single-valued fact {key[0]} {rel}: '{seen[key]}' and '{dst}'"
        seen.setdefault(key, dst)
    return None


def _stale_bundle(ev: Evidence, _: list[Trigger]) -> str | None:
    as_of = iso_date(ev.as_of)
    if as_of is None or not _PRESENT.search(ev.question):
        return None
    newest = max((d for r in ev.records if (d := iso_date(r.get("published_at")))), default=None)
    if newest is None or (as_of - newest).days <= BUNDLE_STALE_DAYS:
        return None
    return (
        f"present-tense question, but the newest record in the evidence ({newest}) is {(as_of - newest).days} days old"
    )


# fmt: off
PACK = Pack(
    "risk_data", "Risk data quality", "BCBS 239 (Principles for effective risk data aggregation and risk reporting, "
    "January 2013)", "BCBS 239 Principle 3 (Accuracy and Integrity), Principle 5 (Timeliness)",
    (
        pack_rule("risk_data", "POL-019", "Conflicting current values for one fact", "HIGH", "BCBS 239",
                  "Principle 3 (Accuracy and Integrity): 'accurate and reliable risk data'; Principle 7: reports "
                  "'should be reconciled and validated'", URL_BCBS,
                  "structure: two current edges, same source and single-valued relation", _conflicting_values),
        pack_rule("risk_data", "POL-020", "Evidence base too old for a present-tense question", "MEDIUM",
                  "BCBS 239", "Principle 5 (Timeliness): 'aggregate and up-to-date risk data in a timely manner'",
                  URL_BCBS, "data: record dates vs as_of", _stale_bundle),
    ),
)
# fmt: on
