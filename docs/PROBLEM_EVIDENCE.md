# Problem evidence: what risk and compliance teams face

Research date: 14 December 2026. Written in ASD-STE100 Simplified Technical English.

**Rules for this file**
- Each item below was opened and read in this session. The source is named with publisher, date and URL.
- Each claim is a short paraphrase. No long quotes.
- An item that could not be opened, or whose number was not on the page, is dropped. See "Could not verify".
- Vendor surveys have a commercial interest. The text marks them as "vendor".
- The machine list for the About page is `web/public/evidence.json` (54 items, 5 personas).

## 1. Cost

| Fact | Source |
|---|---|
| Financial institutions spend about US$206.1 billion a year on financial crime compliance. | LexisNexis Risk Solutions study, press release, 27 Sep 2023. [AAP copy](https://aap.com.au/aapreleases/cision20230926ae19305/) |
| One medium-risk KYC review costs about US$2,250 (corporate bank) or US$2,089 (commercial bank). The yearly bill is about US$60 million or US$175 million. | Fenergo (vendor), 22 Oct 2024. [Page](https://www.fenergo.com/newsroom/share-of-banks-losing-clients-to-poor-kyc-practices-surges-to-record-high) |
| The global mean cost of one KYC review was US$2,598, up 17% in a year. The mean review took 82 days (117 days before). Sample: 1,164 executives. | Fenergo (vendor), 15 Nov 2023. [Page](https://www.fenergo.com/newsroom/fenergo-kyc-trends-report-us-investment-banks-navigate-intensified-regulatory-reform) |
| The average firm spends US$72.9 million a year on AML and KYC. 70% lost clients to slow onboarding (67% in 2024). Sample: 600. | Fenergo (vendor), 7 Oct 2025. [Page](https://www.fenergo.com/newsroom/global-financial-institutions-struggle-with-rising-client-losses-and-compliance-costs-as-ai-adoption-increases-fenergo) |
| TD Bank agreed to about US$3 billion in penalties. It admitted it did not monitor US$18.3 trillion of activity in six years. | NBC News (from CNBC), 10 Oct 2024. [Page](https://www.nbcnews.com/business/business-news/td-bank-pleads-guilty-money-laundering-case-will-pay-3-billion-penalti-rcna174912) |
| FinCEN set a US$3.4 billion civil penalty on Binance. The order says Binance filed no SARs. The total across US agencies was about US$4.316 billion. | FinCEN Consent Order 2023-04, 21 Nov 2023. [PDF](https://www.fincen.gov/system/files/enforcement_action/2023-11-21/FinCEN_Consent_Order_2023-04_FINAL508.pdf) |

Gap: I found no sourced figure for analyst hours on adverse media. See "Could not verify".

## 2. Alert quality and manual work

| Fact | Source |
|---|---|
| 37% of firms report false-positive rates above 50%. 25.2% report above 75%. 21.3% do not track the rate. The vendor says the sample is not representative. | SymphonyAI FinCrime Frontier 2026-27 (vendor). [Page](https://www.symphonyai.com/glossary/false-positive) |
| 75% report high false-positive rates. 77% name manual review workload as a major challenge. Sample: 850 risk leaders. The page shows no date. | LSEG Risk Intelligence (vendor). [Page](https://www.lseg.com/en/risk-intelligence/resources/white-paper/the-case-for-real-time-risk-intelligence) |
| 93% check screening results against a second source at least sometimes. 69% do it often or always. Sample: 600, mid-2026. | LSEG, "Closing the gap: from signals to defensible action" (vendor), 2026. [PDF](https://www.lseg.com/content/dam/risk-intelligence/en_us/documents/reports/whitepaper/lseg-risk-intelligence-benchmarksurvey2026_2009.pdf) |
| 58% of firms that screen adverse media still search the web by hand (70% in the US). 74% use an automated vendor. Sample: 400. | Ripjar (vendor), June 2026. [Page](https://ripjar.com/resources/adverse-media-screening-research-2026/) |
| Only about one third of periodic KYC reviews are automated. | Fenergo (vendor), 2025. [Page](https://www.fenergo.com/newsroom/global-financial-institutions-struggle-with-rising-client-losses-and-compliance-costs-as-ai-adoption-increases-fenergo) |
| About 10% of EU suspicious transaction reports are investigated. The rate is unchanged since 2006. About 1% of criminal proceeds are confiscated. Data is from 2014. | Europol, "From Suspicion to Action", 2017. [PDF](https://ag-pssg-sharedservices-ex.objectstore.gov.bc.ca/ag-pssg-cc-exh-prod-bkt-ex/65%20-%20Europol-From%20Suspicion%20to%20Action-2017.pdf) |
| LLMs cut sanctions-screening false positives by 92% and raised detection by 11% against the best fuzzy matcher. This is a preliminary staff paper. | Federal Reserve Board, FEDS 2025-092, Sep 2025. [PDF](https://www.federalreserve.gov/econres/feds/files/2025092pap.pdf) |

Gap: I found no sourced figure for alert backlog size or time to clear an alert.

## 3. Third-party and vendor risk

- **OCC Bulletin 2023-17** (6 Jun 2023) sets a life cycle for third-party risk. Effort scales with risk and criticality. [OCC](https://www.occ.gov/news-issuances/bulletins/2023/bulletin-2023-17.html)
- **OCC Bulletin 2026-46** (11 Sep 2026) proposes to replace it. The OCC, Fed, FDIC and NCUA issued it. It is not enforceable. [OCC](https://occ.gov/news-issuances/bulletins/2026/bulletin-2026-46.html)
- **Verizon DBIR 2025** (23 Apr 2025): third-party involvement in breaches doubled to 30%. Data: over 22,000 incidents, 12,195 breaches. [Verizon](https://www.verizon.com/about/news/2025%2Ddata%2Dbreach%2Dinvestigations%2Dreport)
- **DORA** applies from 17 Jan 2025. Firms keep a register of ICT third-party contracts. The first submission to the ESAs was due 30 Apr 2025. The page is an unofficial site. [Page](https://www.digital-operational-resilience-act.com/)
- **OCC Bulletin 2026-13** (17 Apr 2026) covers third-party products in model risk review. [OCC](https://www.occ.gov/news-issuances/bulletins/2026/bulletin-2026-13.html)

## 4. AI in compliance: how it fails

- **Mata v. Avianca** (S.D.N.Y., 22 Jun 2023). The court fined two lawyers and their firm US$5,000 for fake cases that ChatGPT made up. They kept defending the cases after the court asked. The order says AI use is not wrong in itself, but lawyers must check accuracy. [Order](https://www.nhd.uscourts.gov/sites/default/files/pdf/Mata-v-Avianca-sanctions-order.PDF)
- **Deloitte Australia** (7 Oct 2025). The firm agreed to repay the last instalment of a government report fee. The report had fake citations and a made-up court quote. A revised version disclosed Azure OpenAI use. Sources disagree on the fee (A$440,000 or about US$290,000), so this file gives no fee. [Fortune](https://fortune.com/2025/10/07/deloitte-ai-australia-government-report-hallucinations-technology-290000-refund/)
- **Stanford RegLab and HAI** (30 May 2024). Three vendor legal-research AI tools gave hallucinated answers 17% to 33% of the time. The vendors had claimed to avoid hallucination. [arXiv](https://arxiv.org/abs/2405.20362)
- **Court database** (12 Dec 2026). Damien Charlotin lists 2,420 decisions that found or implied reliance on hallucinated content. 1,610 are from the US. [Database](https://www.damiencharlotin.com/hallucinations/)

## 5. What regulators and buyers expect of AI-assisted work

- **Model risk (US).** SR 26-2 and OCC Bulletin 2026-13 (17 Apr 2026) replace SR 11-7. SR 26-2 also replaces SR 21-8 on BSA/AML systems. The OCC bulletin puts generative and agentic AI out of scope. The agencies plan a request for information on AI. The Fed page for SR 26-2 does not mention AI. I did not open the full guidance PDF. [Fed](https://www.federalreserve.gov/supervisionreg/srletters/sr2602.htm), [OCC](https://www.occ.gov/news-issuances/bulletins/2026/bulletin-2026-13.html)
- **FINRA 2026 report** (9 Dec 2025). It names hallucination, agent autonomy and hard-to-trace reasoning as risks. It points to prompt and output logs, model version tracking and agent action tracking. It also asks for human review of outputs. [FINRA](https://www.finra.org/rules-guidance/guidance/reports/2026-finra-annual-regulatory-oversight-report/gen-ai)
- **Audit trail.** Only 48% of leaders could produce a complete audit trail very easily. 41% are not fully prepared for closer scrutiny. Fewer than 1% fully trust AI-supported screening. What would raise trust: trusted data (40%), regulator explainability (37%), testing (36%), human review (35%). [LSEG 2026](https://www.lseg.com/content/dam/risk-intelligence/en_us/documents/reports/whitepaper/lseg-risk-intelligence-benchmarksurvey2026_2009.pdf)
- **AI adoption.** Use of advanced AI tools in KYC and AML rose from 42% (2024) to 82% (2025) (Fenergo, vendor). Only 28% of adverse-media firms report AI fully deployed (Ripjar, vendor).

## 6. What buyers and users complain about

The evidence here is weaker than in other sections. See "Could not verify".

- **Data and legacy systems.** 86% of banks say poor data management and siloed processes drive client abandonment. 44% name legacy architecture as the top technology challenge. Only 4% have automated most KYC. (Fenergo 2024 and 2023, vendor.)
- **Transaction monitoring.** Compliance officers cite systems with high false positives, poor scalability and hard rule updates. (Fenergo 2023.)
- **Stale and duplicate data.** LSEG 2026 says duplicate records, conflicting information and delayed updates add work for matching systems and investigators.
- **Manual work despite tools.** 74% use an automated adverse-media vendor. 58% still search by hand. (Ripjar 2026.)
- **End-user ID-check complaints** (not analyst tools). Sumsub: TrustScore 1.2 from 295 reviews. Onfido: about 90% of 411 reviews are 1 star. Themes: valid documents rejected, stalled screens, failed liveness checks, wrong PEP flags, no reachable support. Trustpilot does not verify these claims. I read about 20 reviews on each page. [Sumsub](https://www.trustpilot.com/review/sumsub.com), [Onfido](https://www.trustpilot.com/review/onfido.com)

## 7. Buyer personas

Each claim below links to an item above. A Provenant feature claim comes from `README.md` and `docs/USE_CASES.md`, not from the web.

### Risk or KYC analyst
- **Job:** screens names, reads news, writes a memo that a reviewer checks.
- **Daily pain:** manual cross-checks. 69% verify by hand often or always. 58% search the web by hand.
- **Buys on:** a fast, defensible answer. Every claim traces to a source.
- **Objections:** "Will it make up a source?" "Will it hide what it could not find?"
- **Provenant answer:** it checks each `[n]` citation. It abstains before generation if the graph cannot answer. It screens against 74,541 sanctions entities.

### Compliance or risk team lead
- **Job:** owns alert queues and thresholds. Signs off high-risk cases.
- **Daily pain:** alert volume. 37% see false positives above 50%. 21.3% do not track the rate. A KYC review costs about US$2,250.
- **Buys on:** consistent decisions, a human sign-off, rules that can be measured.
- **Objections:** "Does it replace my sign-off?" "Which rule fired?"
- **Provenant answer:** 17 named rules (POL-001 to POL-017). A person signs off each HIGH or CRITICAL finding. A Decision Inbox ticket opens.

### Chief Risk Officer or Chief Compliance Officer
- **Job:** answers to the board and regulators.
- **Daily pain:** enforcement exposure (TD Bank about US$3 billion; Binance US$3.4 billion FinCEN). US model risk guidance leaves generative and agentic AI out of scope, so no clear rule exists yet.
- **Buys on:** a record a regulator can read. Clear human accountability.
- **Objections:** "Which framework does it map to?" "Who is accountable when AI is wrong?"
- **Provenant answer:** an audit record per run and a human halt for risky answers. Provenant does not claim that it makes a firm comply with a law (`docs/USE_CASES.md`).

### Internal audit
- **Job:** tests that controls work and that evidence exists.
- **Daily pain:** only 48% could produce a complete audit trail very easily. FINRA expects prompt and output logs and model version tracking.
- **Buys on:** a trail that can be replayed from claim to source to decision.
- **Objections:** "Can I replay a past run?" "Is the log tamper-evident?"
- **Provenant answer:** each run writes an audit record with checked citations and rule results. This file does not claim tamper-evidence. Check the audit file design before you promise it.

### IT or security reviewer
- **Job:** approves new vendors and data flows.
- **Daily pain:** third-party involvement in breaches is 30%. DORA and OCC guidance push vendor diligence.
- **Buys on:** small attack surface. Data stays local.
- **Objections:** "Does data leave our network?" "What does it call?"
- **Provenant answer:** Provenant calls no LLM and needs no LLM API key. HydraDB runs on loopback by default (`README.md`).

## 8. Standards and governance map

One line per framework: what it asks of an AI-assisted process. "Opened" means the page was read in this session.

| Framework | What it asks | Official URL | Note |
|---|---|---|---|
| OCC 2023-17 | Manage third parties across a life cycle, scaled to risk. Keep diligence and monitoring evidence. | [OCC](https://www.occ.gov/news-issuances/bulletins/2023/bulletin-2023-17.html) | Summary page opened. Full text not opened. |
| FATF R.10 | Identify customer and beneficial owner. Do ongoing due diligence. Use a risk-based approach. | [FATF](https://www.fatf-gafi.org/en/publications/Fatfrecommendations/Fatf-recommendations.html) | Text read in the Oct 2025 PDF (HK Companies Registry copy). FATF site returned 403. |
| FATF R.12 | Detect foreign PEPs. Get senior approval. Establish source of wealth. | same | same |
| FATF R.24 | Keep adequate, accurate, current beneficial ownership data that authorities can reach fast. | same | same |
| EU AMLR and AMLA | One EU rulebook (AMLR 2024/1624, from 2027). AMLA coordinates supervision. | [EC](https://finance.ec.europa.eu/financial-crime/anti-money-laundering-and-countering-financing-terrorism-eu-level_en), [AMLA](https://www.amla.europa.eu/index_en) | Commission summary page. EUR-Lex text not read. |
| DORA | Manage ICT third-party risk. Keep a register. Report major incidents. Test resilience. | [EUR-Lex](https://eur-lex.europa.eu/eli/reg/2022/2554/oj) | Read on an unofficial site. EUR-Lex page was empty for my fetch tool. |
| BCBS 239 | Aggregate risk data and report risk fast and accurately. Most of 31 G-SIBs still had work to do in Nov 2023. | [BIS](https://www.bis.org/publ/bcbs239.htm) | Intro and 2023 progress page read. Principle text not read. |
| SR 26-2 | Risk-based model governance, validation, monitoring. Generative and agentic AI out of scope for now. | [Fed](https://www.federalreserve.gov/supervisionreg/srletters/sr2602.htm) | Confirmed. Replaces SR 11-7. |
| EU AI Act Art. 14 | Design high-risk AI for human oversight: understand limits, resist automation bias, read output, override, stop. | [EUR-Lex (Reg. 2024/1689)](https://eur-lex.europa.eu/eli/reg/2024/1689/oj) | Read on an unofficial mirror ([artificialintelligenceact.eu](https://artificialintelligenceact.eu/article/14/)). That page says Annex III duties apply from 2 Dec 2027. Check the date on EUR-Lex. |
| GDPR Art. 5 | Lawful, purpose-limited, minimised, accurate, time-limited, secure processing. The controller shows compliance. | [EUR-Lex (Reg. 2016/679)](https://eur-lex.europa.eu/eli/reg/2016/679/oj) | Read on an unofficial mirror ([gdpr-info.eu](https://gdpr-info.eu/art-5-gdpr/)). |
| NIST AI RMF 1.0 | Four functions: Govern, Map, Measure, Manage. Define, assess and document human oversight (MAP 3.5). | [NIST](https://www.nist.gov/publications/artificial-intelligence-risk-management-framework-ai-rmf-10) | Full PDF read. |
| COSO ICIF (2013) | Five components of internal control, including monitoring. | [COSO](https://www.coso.org/guidance-on-ic) | Page names five components. It lists only monitoring. |

Not mapped, because I could not open an official or mirror page: ISO/IEC 42001 and SOX section 404. See below.

## 9. Could not verify (dropped)

1. G2, Gartner Peer Insights, TrustRadius, Capterra, GetApp and Software Advice review pages: HTTP 403. PeerSpot pages showed no review text. So I have no verified "3 or more examples" set of analyst-tool complaints (speed, cost per seat, hard integration, no audit trail).
2. Reddit: my fetch tool blocks the domain. I did not try other routes. LinkedIn: not tried.
3. A TrustRadius reviewer note on Dow Jones Risk & Compliance (poor UX): seen only in a search snippet.
4. One Trustpilot review of ComplyAdvantage (3 stars, 24 Aug 2026, screening-only scope): opened, but one review is not a pattern.
5. Cost per seat for any screening or adverse-media tool: not found.
6. Analyst hours or share of time on adverse media: not found.
7. Alert backlog size and time to clear an alert: not found.
8. NICE Actimize "about 95% false positives": the PDF returned 404. A search snippet only.
9. "More than 90%" (McKinsey) and "85% to 95%" (ACAMS) false-positive claims: second-hand only.
10. Thomson Reuters 26-day onboarding average (2016 and 2017): search snippet only. Also old.
11. Deloitte Australia contract and refund amounts: sources conflict.
12. Air Canada chatbot case (Moffatt, 2024 BCCRT 149): the decision and the ABA page returned 403.
13. Gartner "over 40% of agentic AI projects cancelled by 2027": Gartner returned 403.
14. ISO/IEC 42001: iso.org and ANSI returned 403.
15. SOX section 404 and PCAOB AS 2201: not opened.
16. EBA outsourcing guidelines: not opened.
17. EUR-Lex pages (DORA, AMLR, AI Act): the pages were empty for my fetch tool. I used the EC page and unofficial mirrors instead.
18. DOJ press pages for Binance: empty. I used the FinCEN consent order instead.
19. Verizon prior-year third-party share (15%): the page only says "doubled". Not used as a number.
20. BCBS 239 principle-level wording (accuracy, completeness, timeliness): not read.
21. SR 26-2 full PDF: not opened. The OCC bulletin text is the source for the AI scope statement.
22. IBM AML and SAML-D datasets, Bretton AI "L1 AML Bench", Castellum.AI 500-case benchmark: search snippets only.
23. FinTextQA and FinDER licences, BizBench size, FinQA, HotpotQA and 2WikiMultiHopQA sizes: not on the pages I opened.
24. Verizon 2026 DBIR (covers Nov 2024 to Oct 2025): the page I opened shows no third-party figure.

Total dropped or unverified: 24.
