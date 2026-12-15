# Policy packs

The governance engine (`src/provenant/governance.py`) decides what a finding can do. No LLM reads or sets risk.
The core rules (POL-001..006) check graph relations and keywords. The policy packs (POL-007..027, in
`src/provenant/packs/`) check structure and data: screening hits, ownership stakes, edges, record dates, publishers,
and the figures, personal data and wording in the draft.

Each rule has a framework, an exact citation and the URL of the official text. We read each citation from that text
(December 2026). A decision shows them in `decision.rule_citations`, so a ticket or an audit record tells why a rule
fired.

## Packs and rules

Basis: "structure" = graph edges. "data" = values in records, hits, stakes or tenant settings. "text" = word
patterns in the draft or the evidence.

| Pack | Rule | Framework and citation | Official text | What is checked | Basis | Severity |
|---|---|---|---|---|---|---|
| core (always on) | POL-001 Litigation and enforcement | Provenant corp-diligence-v1 | `policies/default_corporate_risk_policy.md` | `SUED`/`REGULATES` edge, or litigation terms in the evidence | structure + text | CRITICAL |
| core | POL-002 M&A and ownership change | same | same | `ACQUIRED`/`INVESTED_IN`/`OWNS` edge, or M&A terms | structure + text | HIGH |
| core | POL-003 C-suite turnover | same | same | turnover terms in the evidence | text | HIGH |
| core | POL-004 Financial or security disruption | same | same | disruption terms in the evidence | text | HIGH |
| core | POL-005 Superseded fact | same | same | a retired edge on the reasoning path | structure | HIGH |
| core | POL-006 Epistemic integrity | same | same | graph not answerable, citation check failed, or any engine error (fail closed) | structure | CRITICAL |
| sanctions_aml | POL-007 Strong sanctions match | OCC 2023-17 due diligence: owners "subject to sanctions by the Office of Foreign Assets Control" | [OCC 2023-17](https://www.occ.gov/news-issuances/bulletins/2023/bulletin-2023-17.html) | a `sanctions_hits` row with `strong_match`, or score 0.85 or more | data | CRITICAL |
| sanctions_aml | POL-008 Possible match | OFAC screening, partial name match | [OFAC SDN list](https://sanctionslist.ofac.treas.gov/Home/static/sdn.html) | a hit that is not strong, with score 0.5 or more | data | MEDIUM |
| sanctions_aml | POL-009 Layered ownership | 31 CFR 1010.230; FATF Rec. 10 | [31 CFR 1010.230](https://www.law.cornell.edu/cfr/text/31/1010.230) | a chain of 2 or more current `OWNS`/`CONTROLS` hops | structure | MEDIUM |
| sanctions_aml | POL-010 PEP through ownership | FATF Rec. 12 | [FATF Recommendations](https://www.fatf-gafi.org/content/dam/fatf-gafi/recommendations/FATF%20Recommendations%202012.pdf.coredownload.inline.pdf) | an ownership edge on the path and a PEP term in the evidence | structure + text | HIGH |
| sanctions_aml | POL-021 Blocked by aggregated ownership | OFAC FAQ 401 (50 Percent Rule, released 13 Aug 2014): ownership by blocked persons is added; indirect ownership counts only through entities that are themselves blocked | [OFAC FAQ 401](https://ofac.treasury.gov/faqs/401) | blocked status starts at strong hits and moves to each entity that blocked owners hold 50% or more of in total. It repeats until nothing changes | data | CRITICAL |
| sanctions_aml | POL-022 Beneficial owner at 25% or more | AMLR, Reg. (EU) 2024/1624 Art. 52(1): 25% or more, direct or indirect; along a chain the shares are multiplied, and the chains are added. 31 CFR 1010.230(d)(1): "25 percent or more of the equity interests" | [AMLR](http://data.europa.eu/eli/reg/2024/1624/oj) | an ultimate owner (no owner of its own in the data) with an effective interest of 25% or more | data | MEDIUM |
| third_party | POL-011 Critical-vendor event | OCC Bulletin 2023-17, ongoing monitoring of critical activities | [OCC 2023-17](https://www.occ.gov/news-issuances/bulletins/2023/bulletin-2023-17.html) | a vendor from the tenant's `critical_vendors` is an end of a `SUED`/`REGULATES` edge, or a record names it with a disruption term | data + structure | HIGH |
| ict_resilience | POL-018 ICT incident at a registered ICT provider | DORA, Reg. (EU) 2022/2554: Art. 28(3) register of ICT third-party arrangements; Art. 3(8) "ICT-related incident"; Art. 19(1) report major incidents | [DORA](http://data.europa.eu/eli/reg/2022/2554/oj) | a provider from the tenant's `ict_providers` is an end of a `SUED`/`REGULATES` edge, or a record names it with an incident term (outage, ransomware, DDoS, breach, malware ...) | data + structure | HIGH |
| model_risk | POL-012 Unsupported figure | FINRA 2026 oversight report, GenAI section | [FINRA 2026](https://finra.org/rules-guidance/guidance/reports/2026-finra-annual-regulatory-oversight-report/gen-ai) | each number, percent or amount in the draft is in a cited record | data | HIGH |
| model_risk | POL-013 Stale cited evidence | FINRA 2026: "inaccurate client or market data" | same | present-tense question, and the newest cited record is more than 30 days older than the newest record in the bundle | data | MEDIUM |
| model_risk | POL-014 Superseded fact in the draft | NIST AI 100-1 MEASURE 2.9: output "interpreted within its context"; FINRA 2026 | [NIST AI RMF 1.0](https://nvlpubs.nist.gov/nistpubs/ai/NIST.AI.100-1.pdf) | the draft names the target of a retired edge, but not the current successor | structure | HIGH |
| model_risk | POL-015 Single-publisher conclusion | EU AI Act Art. 14 (human oversight); SR 26-2 Model Validation: "supplementing model output with complementary analysis and information" | [EU AI Act](http://data.europa.eu/eli/reg/2024/1689/oj), [SR 26-2](https://www.federalreserve.gov/supervisionreg/srletters/SR2602a1.pdf) | see "POL-015" below | data | HIGH |
| risk_data | POL-019 Conflicting current values | BCBS 239 Principle 3 (Accuracy and Integrity); Principle 7: reports "should be reconciled and validated" | [BCBS 239](https://www.bis.org/publ/bcbs239.pdf) | two current edges with the same source and the same single-valued relation (`CEO_OF`, `COACHES`, `HAS_STATUS`, `PLAYS_FOR`) but different targets | structure | HIGH |
| risk_data | POL-020 Evidence base too old | BCBS 239 Principle 5 (Timeliness): "up-to-date risk data in a timely manner" | same | present-tense question, and the newest record is more than 90 days older than `as_of` | data | MEDIUM |
| data_protection | POL-016 Personal data not in evidence | GDPR / UK GDPR Art. 5(1)(c) (data minimisation) | [GDPR](http://data.europa.eu/eli/reg/2016/679/oj) | an email, phone, US SSN or UK NI number in the draft that is not in the evidence | text | CRITICAL |
| data_protection | POL-023 Draft decides an individual's outcome | GDPR Art. 22(1): no decision "based solely on automated processing" with legal or similar effect; Art. 22(3): "right to obtain human intervention" | same | the draft recommends a decision about a person ("we should decline the loan application", "must terminate the employee") | text | HIGH |
| market_conduct | POL-017 MNPI wording | MAR, Reg. (EU) No 596/2014 Art. 7 (inside information), Art. 14 (prohibitions) | [MAR](http://data.europa.eu/eli/reg/2014/596/oj) | wording such as "not yet announced", "insider", "confidential", "leaked" | text | HIGH |
| ai_transparency | POL-024 Public AI text with no disclosure | EU AI Act Art. 50(4), second subparagraph | [EU AI Act](http://data.europa.eu/eli/reg/2024/1689/oj) | `audience` is `public`, the draft has no "AI-generated" disclosure, and no `accountable_owner` is set (the exception for human review and editorial responsibility) | data + text | MEDIUM |
| ai_transparency | POL-026 Cited evidence without provenance | EU AI Act Art. 12(2) (logs for traceability, high-risk systems); NIST AI 100-1 MEASURE 2.8 | same | a cited record has no `source` and no `url` | data | MEDIUM |
| internal_control | POL-025 Draft gives control assurance | 15 U.S.C. 7262(a)(2) (management assessment) and 7262(b) (auditor attestation), SOX s.404 | [15 U.S.C. 7262](https://www.law.cornell.edu/uscode/text/15/7262) | wording such as "internal controls are effective", "no material weakness" | text | HIGH |
| uk_smcr (off by default) | POL-027 No named accountable person | FCA COCON 2.2.1R SC1; COCON 4.2 guidance on SC1: each area "clearly assigned to a particular individual" | [FCA COCON](https://api-handbook.fca.org.uk/files/sourcebook/COCON.pdf) | another rule made the finding HIGH or CRITICAL, and the tenant has no `accountable_owner` | data | HIGH |
| cyber_security | POL-028..031 Ransomware, 4th-party supply chain, exploited CVE, 4-day Form 8-K cyber review | SEC 17 CFR 229.106; NIST SP 800-161r1; CISA KEV / NIS2 | [SEC 33-11216](https://www.sec.gov/files/rules/final/2023/33-11216.pdf) | ransomware/zero-day, supply-chain compromise, `CVE-YYYY-NNNN+`, Form 8-K Item 1.05 | text | HIGH / CRITICAL |
| financial_credit | POL-032..035 Rating downgrade, debt default, going-concern / restatement, liquidity crisis | Basel III CRE20/CRE36/LCR; PCAOB AS 2415; SOX s.302 | [Basel III CRE36](https://www.bis.org/basel_framework/chapter/CRE/36.htm) | downgrade/junk, covenant breach/default, going concern, frozen withdrawals | text | HIGH / CRITICAL |
| bribery_corruption | POL-036..039 Bribery/FCPA, accounting/wire fraud, EAR/ITAR export control, AML layering | 15 U.S.C. 78dd-1; UKBA 2010; 18 U.S.C. 1348; 15 CFR 744; FATF Rec. 3 & 24 | [DOJ FCPA](https://www.justice.gov/criminal/criminal-fraud/foreign-corrupt-practices-act) | bribery/kickback, embezzlement/Ponzi, BIS Entity List, money laundering | text | CRITICAL |
| esg_labor_human_rights | POL-040..042 Forced labor / UFLPA, EPA toxic spill / greenwashing, FDA Class I / OSHA fatality | 19 U.S.C. 1307 UFLPA; EPA Enforcement; FDA 21 CFR Part 7 | [UFLPA](https://www.cbp.gov/trade/forced-labor/UFLPA) | forced/child labor, toxic spill/EPA fine, Class I recall / workplace fatality | text | HIGH / CRITICAL |
| antitrust_ip_legal | POL-043..045 Trade-secret theft / injunction, cartel / blocked merger, CFIUS / NSIA divestment | DTSA 18 U.S.C. 1836; Sherman Act; 31 CFR Part 800 | [CFIUS](https://home.treasury.gov/policy-issues/international/the-committee-on-foreign-investment-in-the-united-states-cfius) | patent injunction / trade-secret theft, price fixing / cartel, CFIUS / asset freeze | text | HIGH |
| ai_safety_governance | POL-046..050 Prompt injection in evidence, unhedged advice in draft, alias collision, FATF embargoed jurisdiction, vendor concentration | OWASP LLM01; FINRA Rule 2210; FATF High-Risk Jurisdictions; OCC 2023-17 / DORA Art. 29 | [OWASP LLM01](https://genai.owasp.org/llmrisk/llm01-prompt-injection/) | override payload, promissory advice in draft, multi-match collision, DPRK/Iran/Syria/Crimea, sole supplier | data + text | MEDIUM / HIGH / CRITICAL |

Each rule sends the finding to `HUMAN_APPROVAL_REQUIRED`. CRITICAL is the strongest result. The engine has no
"block" action: a block is a CRITICAL ticket that a human must decide.

### POL-015: how sources are counted

- One publisher is one source. The publisher is the record's `source` name; if that is empty, it is the URL host.
  Two records from the same publisher count as one source. Records from two publishers count as two.
- The rule runs only when another rule made the finding HIGH or CRITICAL.
- It fires only when all cited records come from one publisher AND no record from a different publisher in the
  retrieved evidence supports the same claim. A record "supports the claim" when it has at least half of the key
  words of the draft's `Answer:` line. A record that is not cited can clear the rule.

## Severity aggregation

- The risk tier is the highest severity of the rules that fired.
- Two or more MEDIUM hits from different packs raise the tier to HIGH. The engine adds an `AGGREGATION: ...` line
  to `escalation_reasons`. Two MEDIUM hits from the same pack stay MEDIUM, because they are usually one signal.
- Rules only add triggers. Nothing in the evidence or in a draft can lower a tier or clear a rule.
- Bad input data (for example an ownership percentage over 100, or a sanctions hit that is not an object) fails
  closed: CRITICAL, POL-006.

## Tenant configuration

`policies/packs.json` is optional. Without it, all packs that are on by default run (all except `uk_smcr`), and
there are no vendor lists. Copy `policies/packs.example.json` to start.

```json
{
  "default": {"critical_vendors": ["CloudCo"], "ict_providers": ["CloudCo"], "accountable_owner": ""},
  "tenants": {"uk-bank": {"enabled": ["uk_smcr"], "accountable_owner": "Head of Risk (SMF4)"},
              "us-fund": {"disabled": ["ict_resilience"]}}
}
```

- `pack_settings(tenant)` returns the `Evidence` keyword arguments: `packs`, `critical_vendors`, `ict_providers`,
  `accountable_owner`. A tenant entry replaces the default entry key by key.
- `enabled` turns on a pack that is off by default. `disabled` turns a pack off. You can not disable `core`. An
  unknown pack id raises `PolicyError`.
- **To make POL-011 fire:** put the vendor names in `critical_vendors` and pass the result of `pack_settings` into
  `Evidence`: `Evidence(..., **pack_settings(tenant))`. Without a vendor list, POL-011 does not fire, because
  Provenant does not decide which vendors are critical. POL-018 works the same way with `ict_providers`.
- `list_packs(enabled)` gives each pack with its id, title, framework, citation, `enabled`, `default_on` and
  `can_disable`, and each rule with its severity, framework, citation, basis and URL. `/api/policies` and an MCP
  tool can send this as it is.
- Custom uploads (POL-1xx) still work. They can not use an id that a built-in rule uses.

## Inputs the harness must send

All `Evidence` fields have defaults. A caller that does not send a field gets the old behaviour for that field.

| Field | Source | Used by |
|---|---|---|
| `draft` | the draft answer in `verify_and_commit` | POL-012, 014, 015, 016, 017, 023, 024, 025, 026 |
| `question` | the bundle's question | POL-013, 020 |
| `records` | `b["items"]` (n, text, source, url, published_at) | POL-010, 011, 012, 013, 015, 016, 018, 020, 026 |
| `sanctions_hits` | `screening.screen()` results for the entities on the path | POL-007, 008, 021 |
| `as_of` | today's date as ISO text, or the `as_of` argument of `prepare_evidence` | POL-020 |
| `ownership` | stakes `{"owner", "owned", "pct"}` (0 to 100) from a registry; an `OWNS`/`CONTROLS` edge with a `pct` key also counts | POL-021, 022 |
| `audience` | `"internal"` (default), `"client"` or `"public"` | POL-024 |
| `packs`, `critical_vendors`, `ict_providers`, `accountable_owner` | `**pack_settings(tenant)` | pack selection, POL-011, 018, 024, 027 |

`citations` must be the `citation_report` output with its `cited` list. The harness already sends it. Without
`cited`, the engine thinks that all records are cited.

## Limits

- These checks are deterministic patterns. They find the problems they describe and nothing more. Wording that is
  not in the lists, or personal data in a format that the patterns do not know, gets through. A human signs each
  HIGH and CRITICAL finding, and in standard mode each finding.
- SR 26-2 footnote 3 says that generative and agentic AI are not in its scope. For LLM drafts we cite FINRA, NIST
  AI RMF and the EU AI Act, and we cite SR 26-2 only for its general principles.
- EU AI Act Art. 12 and Art. 14 apply to high-risk AI systems. Most Provenant uses are not high-risk under Annex III.
  POL-015 and POL-026 use these articles as good practice, not as a legal duty.
- POL-012 compares numbers, not meaning. "12%" in a record supports "12 employees" in a draft. Scale words are not
  converted ("4,500 million" does not match "4.5bn").
- POL-015 uses a word-overlap test for "the same claim". A paraphrase with different words does not count as
  support, and a record about a different event with the same words can count.
- POL-021 and POL-022 need ownership data. Provenant does not load company registries yet, so these rules fire only
  when a caller sends `ownership` or `pct` on edges. POL-022 can not tell a natural person from a company. It
  reports ultimate owners in the data, which can be companies.
- POL-023 finds recommendation wording only. It does not know if the decision has a legal effect, or if an Art.
  22(2) exception applies. A human decides that.
- POL-024 trusts `audience`. Provenant does not know where a user publishes a text.
- ISO/IEC 42001 and the COSO framework are paid texts. We did not read them, so no rule cites them. FATF Rec. 24
  and 25 are covered through the AMLR and FinCEN 25% rules. MiFID II gave no check that POL-017 does not already do.
- The FinCEN and SOX links go to the Cornell LII copy, because eCFR blocked automated reads. Some texts are changing:
  the US agencies proposed new TPRM guidance in September 2026, and FinCEN proposed changes to 31 CFR 1010.230 in
  November 2026. Check the citations again when these become final. This is not legal advice.
