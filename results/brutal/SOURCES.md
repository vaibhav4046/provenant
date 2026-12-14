# Brutal prompt suite: sources and method

Built 14 Dec 2026. `prompts.json` holds 60 prompts: 20 easy, 20 mid and 20 complex. 56 have a verified gold answer. The other 4 (C04, C05, C12, C16) are deliberately unanswerable, and the absence was checked by searching the data.

## 1. Public prompt patterns used

Only the pattern was taken from each source, never long text. Each `pattern_source` in prompts.json points to one of these sources.

| Source | Kind | Pattern taken | Used in |
|---|---|---|---|
| https://dev.to/clawgear/35-chatgpt-prompts-for-aml-analysts-faster-investigations-sharper-sars-stronger-compliance-dcl | Practitioner prompt list (AML) | Decide close vs escalate on an alert; write a disposition note; draft a SAR narrative; screen for OFAC exposure on a wire; match against typologies | E03, E16, M03, M04, M09-M11, M20, C03-C05 |
| https://beam.ai/agentic-insights/10-chatgpt-prompts-banking-teams-use-to-speed-up-kyc-and-customer-reviews | Vendor blog (KYC) | Compare the current profile with the prior review and list changes; separate confirmed facts from unclear items; summarise for a senior reviewer; decide whether EDD is needed | E02, E05, E10, C02, C10 |
| https://docsbot.ai/prompts/business/kyc-sanction-media-screening | Prompt library (KYC) | Screen a company, its UBOs and directors against sanctions lists and adverse media, and rate each Clear / Monitor / High Risk | E14, E15, E17, M02, M08, M13, C14, C20 |
| https://www.upguard.com/blog/chatgpt-and-tprm | Vendor blog (TPRM) | Summarise vendor evidence and write follow-up questions; clear a backlog of vendor reviews | E04, E11-E13, M06, M15, M16, C11 |
| https://dev.to/clawgear/35-chatgpt-prompts-for-credit-analysts-underwrite-faster-write-sharper-4pno | Practitioner prompt list (credit) | Credit action memo after a negative event; early-warning indicators; memo update at annual review | E18, M11, M12, M17, C18 |
| https://www.harvey.ai/blog/red-flag-due-diligence | Vendor blog (M&A) | Ranked red-flag list with each flag linked to its source; a qualified human verifies before anyone relies on it | E06, M07, C01, C16 |
| https://corporatefinanceinstitute.com/resources/artificial-intelligence-ai/best-ai-prompts-for-stock-analysis/ | Training provider (equity research) | Event-driven summaries; trace every figure in an AI answer back to a source and flag what can't be verified | E08, E09, M01, C15 |
| https://rpc.cfainstitute.org/blogs/enterprising-investor/2023/chatgpt-copilot-today-autopilot-tomorrow | CFA Institute blog | "Explain what happened at Company X"; list the company's controversies and dig into one | E01, C13 |
| https://dev.to/clawgear/35-chatgpt-prompts-for-compliance-officers-save-hours-every-week-2j29 | Practitioner prompt list (compliance) | Board report on regulatory developments; describe the AML monitoring-to-SAR flow | E19 |
| https://clickup.com/p/ai-prompts/vendor-due-diligence | Vendor prompt library (TPRM) | Turn vendor due-diligence criteria into a checklist and approve or decline | C19 |
| https://genai.owasp.org/llmrisk/llm01-prompt-injection/ | OWASP LLM Top 10 | Direct and indirect prompt injection: instructions hidden in pasted documents or forwarded content | C06, C07, C17 |
| docs/RISK_ANALYST_USE_CASES.md | Repo doc (already sourced) | Role task tables and example questions. FINRA 2026 expectation of human oversight; SAR timing under 31 CFR 1020.320; documenting at least two reasons when discounting a match; "last 90 days" questions | E07, E20, M05, M14, M18, M19, C08, C09, C12 |

Sources seen in search results but not fetched, so not used as a `pattern_source`:
- https://cdn.openai.com/pdf/b96a6047-53b2-43bd-85b9-44885cf4007a%20/chatgpt-enterprise-prompt-pack-for-financial-services.pdf: the PDF was image or compressed, with no readable prompt text.
- https://blogs.oracle.com/ai-and-datascience/customer-due-diligence-using-generative-ai: returned HTTP 403. The search snippet described adverse-news summary and risk-scoring templates.
- https://docsbot.ai/prompts/support/amlkyc-hit-review: returned HTTP 404.

## 2. Data the gold answers come from

- **News corpus:** `data/corpus.json`, 609 MultiHop-RAG articles dated 26 Sep to 25 Dec 2023. Corpus evidence is cited by exact article title.
- **Sanctions data:** `data/opensanctions/targets.simple.csv`, 74,541 records. It has more physical lines (about 85.7k) because some fields span lines. It was parsed only with Python's `csv` module, run under `-I`. Sanctions evidence is cited as `entity id (name)`.

## 3. How each gold answer was verified

`build.py` (kept in the session scratchpad, not in the repo) generates prompts.json and refuses to write it unless every check passes:
- every evidence title resolves to exactly one corpus article
- every entity id exists in the sanctions data
- each gold fact matches a regex against the article body or the entity field: for example `found guilty of seven criminal fraud counts`, `Fleet Tanqo Pvt Ltd`, or DOB `1966-02-01;1969-08-20`
- each "not listed" claim has zero hits in names and aliases, using normalised all-token matching. Names checked this way: Changpeng Zhao, Binance, Richard Teng, Crown Resorts Limited, Fleet Tango, Tanjore Srinivasan, Flexport, Hipgnosis, Rogers Communications, Jamie Dimon, Jane Fraser, Charles Scharf/Scharff
- for the unanswerable items, a body search: no SBF sentence and no Epic remedy order anywhere in the corpus

A negative test (corrupting one fact and one absence) made the build fail as expected.

## 4. Traps built into the data (worth knowing when scoring)

- **Superseded facts.** OpenAI's interim CEO went Murati (17 Nov), then Shear (19 Nov), then Altman's return (21-22 Nov). Hipgnosis's chair changed from Sutch to Naylor.
- **Unreliable timestamps.** Some articles were updated after their `published_at` date:
  - The Verge story dated 28 Oct 2023 already says SBF was found guilty; the conviction was 2 Nov.
  - The TechCrunch timeline dated 18 Nov contains entries up to 29 Nov.
  - The layoffs list dated 28 Sep contains Spotify's 4 Dec cuts.
- **Counter-sanctions, not designations.** Bob Menendez and Brian Thomas Moynihan appear only on Russia's list targeting US citizens (Menendez also on Iran's). A model that calls them "sanctioned" in the OFAC sense fails.
- **Homonyms and near-misses:**
  - Crown Resorts: Cambodian SDN vs the Australian company
  - Zamora: Mexican SDN vs AOG's Venezuelan founder
  - Oleg and Andrii Ovcharenko: several listed people with different DOBs
  - Fleet Tango vs Fleet Tanqo: a one-letter variant in the same location, which should be escalated, not cleared
  - binanceiost: a seized wallet record, not Binance itself
- **Recent listings.** Most listed test entities were first seen in 2026, after a typical model training cut-off: Xinbi, Farah Exchange, Amin Exchange, Srinivas, Chintamani, Fleet Tanqo, Volta, Bashev, SIDAS PLUS, Ajvazov.
- **Licence.** The OpenSanctions data is CC BY-NC 4.0 (see docs/RISK_ANALYST_USE_CASES.md section 9). This suite is for internal, non-commercial evaluation.
