"""Vendor packs: third-party risk (POL-011, OCC 2023-17) and ICT third-party resilience (POL-018, DORA)."""

from __future__ import annotations

from .base import Evidence, Pack, Trigger, all_texts, has_name, kw_hit, pack_rule

URL_OCC = "https://www.occ.gov/news-issuances/bulletins/2023/bulletin-2023-17.html"
URL_DORA = "http://data.europa.eu/eli/reg/2022/2554/oj"
_OCC = "OCC Bulletin 2023-17 (interagency third-party risk management guidance)"
_DISRUPTION = (
    "breach", "outage", "bankrupt", "insolven", "ransomware", "cyberattack", "cyber attack", "enforcement",
    "consent order", "fined", "sanction", "downgrad", "service disruption",
)  # fmt: skip
# DORA Art. 3(8): an unplanned event that compromises network and information systems (availability, integrity...).
_ICT_INCIDENT = (
    "outage", "cyberattack", "cyber attack", "cyber-attack", "ransomware", "ddos", "denial of service",
    "data breach", "breach", "service disruption", "system failure", "systems failure", "hacked", "malware",
    "data leak", "unavailable",
)  # fmt: skip


def _named_event(vendors: tuple[str, ...], ev: Evidence, terms: tuple[str, ...], label: str) -> str | None:
    names = [v.strip().lower() for v in vendors if len(v.strip()) >= 3]
    for e in ev.edges:
        rel = str(e.get("rel", "")).upper()
        if rel in {"SUED", "REGULATES"}:
            for end in (str(e.get("src") or ""), str(e.get("dst") or "")):
                if end.lower() in names:
                    return f"{label} '{end}': {rel} on reasoning path"
    for t in all_texts(ev):
        tl = t.lower()
        for v in names:
            if has_name(v, tl) and (kw := kw_hit(terms, tl)) is not None:
                return f"{label} '{v}' named in evidence with '{kw}'"
    return None


def _vendor_event(ev: Evidence, _: list[Trigger]) -> str | None:
    return _named_event(ev.critical_vendors, ev, _DISRUPTION, "critical vendor")


def _ict_incident(ev: Evidence, _: list[Trigger]) -> str | None:
    return _named_event(ev.ict_providers, ev, _ICT_INCIDENT, "registered ICT third-party provider")


# fmt: off
THIRD_PARTY = Pack(
    "third_party", "Third-party (vendor) risk", "US interagency TPRM guidance", _OCC,
    (
        pack_rule("third_party", "POL-011", "Critical-vendor disruption or enforcement", "HIGH",
                  "US interagency TPRM", _OCC + ": ongoing monitoring of critical activities", URL_OCC,
                  "data + structure: tenant vendor list", _vendor_event),
    ),
)
ICT_RESILIENCE = Pack(
    "ict_resilience", "ICT third-party resilience (EU financial entities)", "DORA, Regulation (EU) 2022/2554",
    "DORA Art. 3(8) and (10), Art. 19(1), Art. 28(3)",
    (
        pack_rule("ict_resilience", "POL-018", "ICT-related incident at a registered ICT third-party provider",
                  "HIGH", "DORA, Regulation (EU) 2022/2554",
                  "Art. 28(3) register of ICT third-party arrangements; Art. 3(8) 'ICT-related incident'; "
                  "Art. 19(1) report major ICT-related incidents to the competent authority", URL_DORA,
                  "data + structure: tenant ICT register", _ict_incident),
    ),
)
# fmt: on
