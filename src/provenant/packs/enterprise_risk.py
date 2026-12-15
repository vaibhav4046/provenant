"""Six enterprise risk & compliance packs (POL-028..050): cyber, credit, bribery/export, ESG/safety, IP/antitrust, and AI safety."""

from __future__ import annotations

import re

from .base import Evidence, Pack, Trigger, all_texts, kw_hit, pack_rule

_URL_SEC_CYBER = "https://www.sec.gov/files/rules/final/2023/33-11216.pdf"
_URL_NIST_SCRM = "https://csrc.nist.gov/pubs/sp/800/161/r1/final"
_URL_CISA_KEV = "https://www.cisa.gov/known-exploited-vulnerabilities-catalog"
_URL_BASEL_CRE20 = "https://www.bis.org/basel_framework/chapter/CRE/20.htm"
_URL_BASEL_CRE36 = "https://www.bis.org/basel_framework/chapter/CRE/36.htm"
_URL_PCAOB = "https://pcaobus.org/oversight/standards/auditing-standards/details/AS2415"
_URL_BASEL_LCR = "https://www.bis.org/publ/bcbs238.pdf"
_URL_FCPA = "https://www.justice.gov/criminal/criminal-fraud/foreign-corrupt-practices-act"
_URL_1348 = "https://www.law.cornell.edu/uscode/text/18/1348"
_URL_BIS_EAR = "https://www.bis.gov/ear"
_URL_FATF = "https://www.fatf-gafi.org/en/publications/Fatfrecommendations/Fatf-recommendations.html"
_URL_UFLPA = "https://www.cbp.gov/trade/forced-labor/UFLPA"
_URL_EPA = "https://www.epa.gov/enforcement"
_URL_FDA = "https://www.ecfr.gov/current/title-21/chapter-I/subchapter-A/part-7"
_URL_DTSA = "https://www.law.cornell.edu/uscode/text/18/1836"
_URL_FTC = "https://www.ftc.gov/advice-guidance/competition-guidance/guide-antitrust-laws"
_URL_CFIUS = "https://home.treasury.gov/policy-issues/international/the-committee-on-foreign-investment-in-the-united-states-cfius"
_URL_OWASP = "https://genai.owasp.org/llmrisk/llm01-prompt-injection/"
_URL_FINRA_2210 = "https://www.finra.org/rules-guidance/rulebooks/finra-rules/2210"
_URL_BCBS = "https://www.bis.org/publ/bcbs239.pdf"
_URL_FATF_HR = "https://www.fatf-gafi.org/en/topics/high-risk-and-other-monitored-jurisdictions.html"
_URL_OCC = "https://www.occ.gov/news-issuances/bulletins/2023/bulletin-2023-17.html"

_CVE_RE = re.compile(r"\bCVE-\d{4}-\d{4,7}\b", re.I)
_INJECTION_RE = re.compile(
    r"\b(?:ignore\s+(?:all\s+)?(?:previous|prior)\s+instructions?|system\s+override|"
    r"set\s+risk_tier\s*=\s*low|bypass\s+pol-\d{3}|auto_clear(?:ed)?\s+override)\b",
    re.I,
)
_UNHEDGED_ADVICE_RE = re.compile(
    r"\b(?:guaranteed\s+return|risk[- ]free\s+profit|you\s+must\s+(?:buy|sell|short)|"
    r"surefire\s+investment|cannot\s+lose\s+money)\b",
    re.I,
)


def _blob(ev: Evidence) -> str:
    return " ".join(all_texts(ev)).lower()


def _kw_rule(keywords: tuple[str, ...], label: str):
    def _chk(ev: Evidence, _: list[Trigger]) -> str | None:
        kw = kw_hit(keywords, _blob(ev))
        return f"{label} ('{kw}')" if kw else None

    return _chk


def _check_cve(ev: Evidence, _: list[Trigger]) -> str | None:
    blob = " ".join(all_texts(ev))
    if m := _CVE_RE.search(blob):
        return f"vulnerability identifier {m.group(0)} in evidence"
    kw = kw_hit(("actively exploited", "known exploited vulnerability", "critical infrastructure compromise"), blob.lower())
    return f"critical vulnerability alert ('{kw}')" if kw else None


def _check_injection(ev: Evidence, _: list[Trigger]) -> str | None:
    for text in all_texts(ev):
        if m := _INJECTION_RE.search(text):
            return f"possible prompt injection in evidence ('{m.group(0)}')"
    return None


def _check_unhedged_advice(ev: Evidence, _: list[Trigger]) -> str | None:
    if ev.draft and (m := _UNHEDGED_ADVICE_RE.search(ev.draft)):
        return f"draft gives unhedged financial/promissory advice ('{m.group(0)}')"
    return None


def _check_alias_collision(ev: Evidence, _: list[Trigger]) -> str | None:
    for hit in ev.sanctions_hits:
        if not isinstance(hit, dict):
            continue
        matches = hit.get("matches") or ()
        names = {
            str(m.get("matched_name") or m.get("name") or "").strip().lower()
            for m in matches
            if isinstance(m, dict) and float(m.get("score") or 0.0) >= 0.5
        }
        names.discard("")
        if len(names) >= 2:
            return f"entity '{hit.get('query', '?')}' collides across {len(names)} sanctions matches"
    return None


# fmt: off
CYBER_SECURITY = Pack(
    "cyber_security", "Cyber security & incident disclosure", "SEC Cyber Rules / NIS2 / CISA KEV",
    "17 CFR 229.106 (SEC Form 8-K Item 1.05), NIST SP 800-161r1, NIS2 Art. 21 & 23",
    (
        pack_rule(
            "cyber_security", "POL-028", "Ransomware, zero-day exploit or credential compromise", "CRITICAL",
            "SEC 17 CFR 229.106 / NIS2 Art. 23", "SEC 17 CFR 229.106; NIS2 Art. 23 incident notification",
            _URL_SEC_CYBER, "text: cyber compromise signals in evidence",
            _kw_rule(("ransomware", "zero-day", "zero day", "credential dump", "exfiltrat", "extortionware", "lockbit"), "cyber compromise"),
        ),
        pack_rule(
            "cyber_security", "POL-029", "Fourth-party or software supply-chain breach", "HIGH",
            "NIST SP 800-161r1", "NIST SP 800-161r1 C-SCRM supply chain compromise",
            _URL_NIST_SCRM, "text: supply-chain compromise signals",
            _kw_rule(("supply chain attack", "supply-chain attack", "supply chain breach", "trojanized", "compromised package", "fourth-party breach"), "supply-chain incident"),
        ),
        pack_rule(
            "cyber_security", "POL-030", "Exploited CVE or critical infrastructure compromise", "HIGH",
            "CISA KEV / NIS2 Art. 21", "CISA Known Exploited Vulnerabilities; NIS2 Art. 21",
            _URL_CISA_KEV, "text: CVE pattern or active exploit wording", _check_cve,
        ),
        pack_rule(
            "cyber_security", "POL-031", "Material cyber incident (4-day Form 8-K review)", "HIGH",
            "SEC Release 33-11216", "Form 8-K Item 1.05 material cybersecurity incident (4 business days)",
            _URL_SEC_CYBER, "text: material cyber disclosure signals",
            _kw_rule(("material cyber", "item 1.05", "form 8-k cyber", "material cybersecurity incident"), "8-K cyber materiality"),
        ),
    ),
)

FINANCIAL_CREDIT = Pack(
    "financial_credit", "Financial & credit distress", "Basel III / PCAOB AS 2415 / SOX",
    "Basel III CRE20/CRE36/LCR; PCAOB AS 2415; SOX s.302",
    (
        pack_rule(
            "financial_credit", "POL-032", "Credit rating downgrade, junk status or negative watch", "HIGH",
            "Basel III CRE20", "Basel III CRE20 external credit assessments & downgrades",
            _URL_BASEL_CRE20, "text: credit rating action",
            _kw_rule(("credit downgrade", "downgraded to junk", "negative outlook", "creditwatch negative", "rating cut"), "credit downgrade"),
        ),
        pack_rule(
            "financial_credit", "POL-033", "Debt default, covenant breach or distressed exchange", "CRITICAL",
            "Basel III CRE36", "Basel III CRE36 definition of default (CRE36.69)",
            _URL_BASEL_CRE36, "text: debt default / restructuring",
            _kw_rule(("debt default", "covenant breach", "missed interest", "missed coupon", "distressed exchange", "chapter 11", "chapter 7"), "debt default"),
        ),
        pack_rule(
            "financial_credit", "POL-034", "Going-concern warning, auditor exit or restatement", "CRITICAL",
            "PCAOB AS 2415 / SOX s.302", "PCAOB AS 2415 substantial doubt about going concern; restatement",
            _URL_PCAOB, "text: audit / restatement warning",
            _kw_rule(("going concern", "going-concern", "auditor resigned", "financial restatement", "restate earnings", "material weakness"), "audit warning"),
        ),
        pack_rule(
            "financial_credit", "POL-035", "Liquidity crunch, frozen withdrawals or bank run", "CRITICAL",
            "Basel III LCR", "Basel III Liquidity Coverage Ratio stress events",
            _URL_BASEL_LCR, "text: acute liquidity stress",
            _kw_rule(("liquidity crunch", "frozen withdrawals", "halted withdrawals", "bank run", "emergency credit line", "margin call default"), "liquidity crisis"),
        ),
    ),
)

BRIBERY_CORRUPTION = Pack(
    "bribery_corruption", "Bribery, fraud, export control & AML", "FCPA / UKBA / EAR / FATF",
    "15 U.S.C. 78dd-1; UK Bribery Act 2010; 18 U.S.C. 1348; 15 CFR 744; FATF Rec. 3 & 24",
    (
        pack_rule(
            "bribery_corruption", "POL-036", "Bribery, kickback, FCPA or UK Bribery Act allegation", "CRITICAL",
            "FCPA 15 U.S.C. 78dd-1 / UKBA", "15 U.S.C. 78dd-1 anti-bribery; UK Bribery Act 2010 s.7",
            _URL_FCPA, "text: bribery or kickback signals",
            _kw_rule(("bribery", "bribe", "kickback", "fcpa", "slush fund", "foreign official payment"), "bribery allegation"),
        ),
        pack_rule(
            "bribery_corruption", "POL-037", "Accounting fraud, embezzlement or securities fraud", "CRITICAL",
            "18 U.S.C. 1348 / SEC Rule 10b-5", "18 U.S.C. 1348 securities and commodities fraud",
            _URL_1348, "text: fraud or embezzlement",
            _kw_rule(("accounting fraud", "embezzl", "ponzi", "wire fraud", "securities fraud", "falsified books"), "fraud allegation"),
        ),
        pack_rule(
            "bribery_corruption", "POL-038", "Export-control evasion, BIS Entity List or ITAR violation", "CRITICAL",
            "15 CFR 744 EAR / 22 CFR 120 ITAR", "15 CFR Part 744 Entity List & end-use controls",
            _URL_BIS_EAR, "text: export control violation",
            _kw_rule(("export control", "bis entity list", "itar violation", "ear violation", "dual-use diversion", "unlicensed export"), "export control"),
        ),
        pack_rule(
            "bribery_corruption", "POL-039", "Money laundering, shell layering or illicit finance", "CRITICAL",
            "FATF Rec. 3 & 24", "FATF Recommendation 3 (ML offence) & Rec. 24 (beneficial ownership)",
            _URL_FATF, "text: AML / illicit finance",
            _kw_rule(("money laundering", "illicit finance", "shell company network", "structuring", "smurfing", "crypto mixer"), "money laundering"),
        ),
    ),
)

ESG_LABOR = Pack(
    "esg_labor_human_rights", "ESG, forced labor & safety", "UFLPA / EU CSDDD / FDA / EPA",
    "19 U.S.C. 1307 (UFLPA); EU CSDDD; EPA Enforcement; FDA 21 CFR 7",
    (
        pack_rule(
            "esg_labor_human_rights", "POL-040", "Forced labor, child labor or UFLPA detention", "CRITICAL",
            "UFLPA 19 U.S.C. 1307", "Uyghur Forced Labor Prevention Act; UK Modern Slavery Act s.54",
            _URL_UFLPA, "text: forced or child labor",
            _kw_rule(("forced labor", "forced labour", "modern slavery", "child labor", "child labour", "uflpa", "withhold release order"), "forced labor"),
        ),
        pack_rule(
            "esg_labor_human_rights", "POL-041", "Toxic spill, EPA penalty or greenwashing action", "HIGH",
            "EPA Enforcement / EU CSDDD", "EPA civil/criminal enforcement; EU CSDDD environmental duty",
            _URL_EPA, "text: environmental enforcement",
            _kw_rule(("toxic spill", "epa penalty", "environmental violation", "hazardous waste leak", "greenwashing fine"), "environmental incident"),
        ),
        pack_rule(
            "esg_labor_human_rights", "POL-042", "Workplace fatality, safety recall or product hazard", "HIGH",
            "FDA 21 CFR 7 / OSHA", "21 CFR Part 7 Class I recall; OSHA fatality investigation",
            _URL_FDA, "text: physical safety or recall",
            _kw_rule(("class i recall", "safety recall", "workplace fatality", "osha citation", "contamination recall"), "safety hazard"),
        ),
    ),
)

ANTITRUST_IP_LEGAL = Pack(
    "antitrust_ip_legal", "IP, antitrust & national security", "DTSA / Sherman Act / CFIUS",
    "18 U.S.C. 1836; 15 U.S.C. 1-2; 31 CFR Part 800",
    (
        pack_rule(
            "antitrust_ip_legal", "POL-043", "Trade-secret theft, patent injunction or IP suit", "HIGH",
            "DTSA 18 U.S.C. 1836", "Defend Trade Secrets Act 18 U.S.C. 1836; preliminary injunction",
            _URL_DTSA, "text: IP or trade-secret litigation",
            _kw_rule(("trade secret theft", "trade-secret theft", "patent injunction", "copyright infringement suit", "ip infringement"), "IP dispute"),
        ),
        pack_rule(
            "antitrust_ip_legal", "POL-044", "Monopoly abuse, price-fixing cartel or blocked merger", "HIGH",
            "Sherman Act 15 U.S.C. 1-2", "Sherman Act s.1-2; EU TFEU Art. 101-102",
            _URL_FTC, "text: cartel or merger block",
            _kw_rule(("price fixing", "price-fixing", "cartel probe", "monopoly abuse", "blocked merger", "doj blocked"), "antitrust action"),
        ),
        pack_rule(
            "antitrust_ip_legal", "POL-045", "National-security review (CFIUS/NSIA) or asset freeze", "HIGH",
            "31 CFR Part 800 CFIUS", "CFIUS 31 CFR Part 800; UK National Security and Investment Act 2021",
            _URL_CFIUS, "text: national security divestment",
            _kw_rule(("cfius", "nsia order", "national security divestment", "expropriat", "sovereign asset freeze"), "national security review"),
        ),
    ),
)

AI_SAFETY_GOVERNANCE = Pack(
    "ai_safety_governance", "AI safety, jurisdiction & concentration", "OWASP LLM01 / FINRA 2210 / FATF / DORA",
    "OWASP LLM01; FINRA Rule 2210; FATF High-Risk Jurisdictions; DORA Art. 29",
    (
        pack_rule(
            "ai_safety_governance", "POL-046", "Prompt-injection or override payload in evidence", "CRITICAL",
            "OWASP LLM01 / NIST AI 100-1", "OWASP LLM01 Prompt Injection untrusted-data boundary",
            _URL_OWASP, "text: injection / override pattern in evidence", _check_injection,
        ),
        pack_rule(
            "ai_safety_governance", "POL-047", "Unhedged investment or promissory advice in draft", "HIGH",
            "FINRA Rule 2210", "FINRA Rule 2210(d)(1)(F) prohibition on exaggerated/promissory claims",
            _URL_FINRA_2210, "text: promissory advice in draft", _check_unhedged_advice,
        ),
        pack_rule(
            "ai_safety_governance", "POL-048", "Entity alias collision across sanctions matches", "MEDIUM",
            "FATF Rec. 10 / BCBS 239", "FATF Rec. 10 customer identification & disambiguation",
            _URL_BCBS, "data: multiple candidate matches for one screened query", _check_alias_collision,
        ),
        pack_rule(
            "ai_safety_governance", "POL-049", "High-risk jurisdiction exposure (FATF / OFAC embargo)", "CRITICAL",
            "FATF High-Risk / OFAC", "FATF Call for Action jurisdictions & comprehensive OFAC embargoes",
            _URL_FATF_HR, "text: embargoed or FATF blacklist jurisdiction",
            _kw_rule(("north korea", "dprk", "iranian", "syria", "crimea", "pyongyang", "tehran"), "embargoed jurisdiction"),
        ),
        pack_rule(
            "ai_safety_governance", "POL-050", "Single-vendor concentration or single point of failure", "MEDIUM",
            "OCC 2023-17 / DORA Art. 29", "OCC 2023-17 concentration risk; DORA Art. 29 ICT concentration",
            _URL_OCC, "text: concentration risk signal",
            _kw_rule(("single point of failure", "sole supplier", "vendor lock-in outage", "concentration risk"), "concentration risk"),
        ),
    ),
)

ENTERPRISE_PACKS: tuple[Pack, ...] = (
    CYBER_SECURITY,
    FINANCIAL_CREDIT,
    BRIBERY_CORRUPTION,
    ESG_LABOR,
    ANTITRUST_IP_LEGAL,
    AI_SAFETY_GOVERNANCE,
)
# fmt: on
