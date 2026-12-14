# Risk analyst use cases: what the work actually is, and where AI assistants fall short

Research date: 14 December 2026. Public sources only. Every claim links to its source.

**How to read this**
- "Job posting" claims come from public careers pages and job boards. Several job-board pages (The Muse, Built In, Goldman's higher.gs.com) blocked direct fetching, so those claims rely on the search-engine extract of the posting. Postings change, so treat any single one as an example, not the firm's official process.
- **Cron** marks a task that runs on a fixed schedule over a known list, so it is a good fit for scheduled automation.
- If a number (time spent, volumes, cost) is not in a source, it says **not found**. No figures are estimated.
- These are roles, not people. No individual employees are named.

## 0. Regulatory changes in 2026 that affect this work

Some of the core guidance changed this year, and a product team should not build against outdated rules.

| Topic | What changed | Source |
|---|---|---|
| Third-party risk (US banks) | The 2023 interagency guidance ([OCC Bulletin 2023-17](https://www.occ.gov/news-issuances/bulletins/2023/bulletin-2023-17.html)) is still in force. On 11 Sep 2026 the agencies (plus the NCUA for the first time) proposed replacing it. Comments closed 16 Nov 2026. | [OCC Bulletin 2026-46](https://occ.gov/news-issuances/bulletins/2026/bulletin-2026-46.html), [Federal Register 2026-18859](https://www.federalregister.gov/documents/2026/09/15/2026-18859/proposed-third-party-risk-management-guidance), [Skadden](https://www.skadden.com/insights/publications/2026/09/us-federal-banking-agencies-propose-revised-third-party) |
| Model risk | SR 11-7 was superseded on 17 Apr 2026 by revised interagency guidance (Fed letter SR 26-2, [OCC Bulletin 2026-13](https://www.occ.gov/news-issuances/bulletins/2026/bulletin-2026-13.html)). The agencies said they plan a request for information on AI, including generative and agentic AI. | [SR 26-2](https://www.federalreserve.gov/supervisionreg/srletters/sr2602.htm), [OCC release](https://occ.gov/news-issuances/news-releases/2026/nr-occ-2026-29.html), [FDIC FIL](https://www.fdic.gov/news/financial-institution-letters/2026/agencies-revise-interagency-model-risk-management-guidance) |
| Beneficial ownership (FinCEN CDD rule) | In Feb 2026 FinCEN gave exceptive relief on verifying beneficial owners at account opening. In Nov 2026 it proposed amending 31 CFR 1010.230. This is a proposal, not a final rule. | [CDD FAQs (May 2026)](https://www.fincen.gov/system/files/2026-05/CDD-Rule-Consolidated-FAQs.pdf), [Troutman](https://www.troutman.com/insights/beneficial-ownership-gets-a-refresh-fincen-recalibrates-cdd-rule/), [MoFo](https://www.mofo.com/resources/insights/261120-fincen-proposes-codify-beneficial-ownership) |
| UK sanctions | The OFSI Consolidated List stopped updating on 28 Jan 2026. The FCDO's UK Sanctions List is now the single source. | [GOV.UK](https://www.gov.uk/guidance/moving-to-a-single-list-for-uk-sanctions-designations-28-january-2026) |
| CFPB complaints | Complaint narratives stopped being published on 14 Aug 2026. Structured complaint data is still compiled, but I did not confirm whether the public feed updates on a regular schedule. | [Consumer Finance Monitor](https://www.consumerfinancemonitor.com/2026/08/18/cfpb-ends-publication-of-consumer-complaint-narratives-and-data-visualizations/), [CFPB narratives archive](https://www.consumerfinance.gov/foia-requests/foia-electronic-reading-room/cfpb-consumer-complaint-database-narratives-archive/) |

---

## 1. Third-party / vendor risk analyst (TPRM)

**What the regulator expects.** The 2023 interagency guidance covers the whole life of a vendor relationship: planning, due diligence, contracting, ongoing monitoring and termination. Monitoring should be more frequent for higher-risk and critical relationships ([OCC 2023-17](https://www.occ.gov/news-issuances/bulletins/2023/bulletin-2023-17.html)). The full text ([Federal Register, 9 Jun 2023](https://www.govinfo.gov/content/pkg/FR-2023-06-09/html/2023-12340.htm)) lists what a bank may monitor, including:
- changes in business strategy, financial condition and insurance coverage
- audit and testing results, and compliance with laws and the contract
- changes in key personnel, and use of subcontractors and where they are
- how the vendor responds to threats and incidents, and its continuity plans
- external factors, and customer complaints

At due diligence the guidance names "pending litigation", whether the vendor "or any owners are subject to sanctions by the Office of Foreign Assets Control", and its "beneficial ownership". In the EU, the [EBA outsourcing guidelines](https://www.eba.europa.eu/regulation-and-policy/internal-governance/guidelines-on-outsourcing-arrangements) require a register of all outsourcing arrangements, with extra fields for critical ones such as last and next audit dates and sub-contractors.

**What firms ask for.** JPMorgan Chase postings for this role (via search extracts):
- "analyze, interpret, and correlate between financial, operational, a multitude of other types of risk", "cultivating intelligence sources ... hunting for risks and related third-party incidents", and answering "ad-hoc queries on supplier risk" ([The Muse](https://themuse.com/jobs/jpmorganchase/sr-associate-third-party-risk-analyst-corporate-third-party-oversight), [Built In](https://builtin.com/job/third-party-risk-analyst-corporate-third-party-oversight-vp/2980174))
- a separate Third Party Continuous Monitoring team that maintains "supply chain risk and intelligence sources" and reports on supplier risk events ([The Muse](https://www.themuse.com/jobs/jpmorganchase/supplier-controls-intelligence-analyst-senior-associate))

JPMorgan's 10-K treats dependence on vendors, including cloud, data and security providers, as a source of operational risk ([FY2025 10-K](https://www.sec.gov/Archives/edgar/data/19617/000162828026008131/jpm-20251231.htm)).

| Tier | Task | Cron? |
|---|---|---|
| Routine | Screen the vendor list against sanctions lists and news for incidents, breaches, litigation and leadership changes | **Yes** (daily) |
| Routine | Triage monitoring alerts (news, cyber ratings, financial-health feeds) and log incidents | **Yes** |
| Routine | Answer ad hoc stakeholder questions ("is vendor X OK?") | No |
| Mid | Investigate a vendor incident (breach, outage, lawsuit) and write an impact memo | No |
| Mid | Due diligence on a new vendor: ownership, sanctions, litigation, financial condition, subcontractors | No |
| Long | Periodic risk re-assessment of critical vendors, frequency based on risk tier | **Yes** (quarterly/annual) |
| Long | Keep the outsourcing register up to date (EBA) and flag concentration on one provider for board reporting | **Yes** |

- **Inputs:** internal vendor inventory and risk tiers, contracts, SOC reports and audits, sanctions lists, news, court records, company filings, financial data.
- **Outputs:** risk rating, due-diligence memo, incident log entry, escalation, remediation plan, board/MI report, audit evidence.
- **Time spent and volumes:** not found. One survey data point: a Deloitte/OneTrust page cites a 2025 survey in which 93% of TPRM leaders reported low maturity in AI-enabled TPRM ([Deloitte](https://www.deloitte.com/us/en/alliances/articles/onetrust-ai-and-data-driven-third-party-risk-management)).
- **Where a typed-prompt assistant fails:**
  - It has no live news or court data, so "in the last 90 days" questions get stale or invented answers.
  - It cannot see the firm's own vendor inventory.
  - It does not follow vendor -> parent -> sanctioned owner links.
  - It keeps no record of what was checked and when, which is exactly what the guidance's documentation expectations require.
- **Example questions:**
  1. "Which vendors on our critical list had a CEO or CFO change, a data breach, or a new lawsuit in the last 90 days? Cite each source."
  2. "Is any owner or parent company of [vendor] on the OFAC SDN or UK sanctions list, directly or through a subsidiary?"
  3. "Which fourth parties (subcontractors) do more than three of our critical vendors rely on? That is our concentration risk."

## 2. KYC / KYB / AML due-diligence analyst (incl. adverse media, sanctions, PEP)

**What the rules require.**
- **FinCEN CDD rule (2016):** risk-based ongoing due diligence, including keeping customer and beneficial-owner information current on a risk basis ([81 FR 29398](https://www.federalregister.gov/documents/2016/05/11/2016-10567/customer-due-diligence-requirements-for-financial-institutions)). See section 0 for the 2026 changes.
- **FATF Recommendation 10:** identify and verify beneficial owners, carry out ongoing due diligence, and set the depth of checks using a risk-based approach ([FATF Recommendations](https://www.fatf-gafi.org/content/dam/fatf-gafi/recommendations/FATF%20Recommendations%202012.pdf.coredownload.inline.pdf)).
- **Wolfsberg Group FAQs on negative news screening (2022):** negative news means public information relevant to financial-crime risk. They say there is no single agreed method, and that the value of screening depends on how credible the source is ([Wolfsberg](https://wolfsberg-group.org/resources/20/118), [summary](https://natlawreview.com/article/wolfsberg-group-releases-guidance-negative-news-screening)).

**What firms ask for.**
- **Citi** "KYC Operations Analyst (Periodic Refresh)": updated adverse media searches, sanctions and PEP screening at renewal. Another Citi role reviews watchlist and adverse-media matches in an internal screening tool ([Citi](https://jobs.citi.com/job/mumbai/kyc-operations-analyst-periodic-refresh/287/100339389856), [Citi KL](https://jobs.citi.com/job/kuala-lumpur/kyc-operations-analyst-2-c10-kuala-lumpur/287/102929657072)).
- **HSBC:** "execute and review negative media alerts, and perform sanction & PEP screening" at onboarding and periodic review ([HSBC](https://apply.careers.hsbc.com/job/Kowloon-City-Client-Lifecycle-Management-Analyst-Kowl/1332744257)).
- **Barclays:** a dedicated "Adverse Media Screening - SME" role for complex alerts ([Barclays](https://search.jobs.barclays/job/gurugram/adverse-media-screening-sme/13015/97188743904)).
- **Documentation standards:** one posting requires "at least two separate factors/reasonings" to be recorded when discounting a match (via [search summary of KYC postings](https://www.robertwalters.co.uk/riskcompliance/jobs/financialcrime/1919619-kyc-associate.html); the exact posting was not isolated).

| Tier | Task | Cron? |
|---|---|---|
| Routine | Sanctions, PEP and adverse-media screening; discount or confirm each hit with written reasons | **Yes** (re-screen daily when lists change) |
| Routine | Collect and check documents and ownership structures at onboarding | No |
| Mid | Enhanced due diligence on a high-risk client: source of wealth, complex ownership chains, negative news write-up | No |
| Mid | Event-driven review after a trigger (news hit, ownership change, new sanctions designation) | Triggered |
| Long | Periodic KYC refresh, with frequency set by risk rating and the deadline set by policy | **Yes** |
| Long | Ongoing screening of the whole book against list updates | **Yes** |

- **Inputs:** sanctions lists (OFAC, UK, EU, UN), PEP data, news archives, company registries and beneficial-ownership registers (such as the UK PSC register), LEI data, internal CRM and KYC files.
- **Outputs:** customer risk rating, EDD memo, hit disposition with rationale, escalation to financial crime, an exit or retain recommendation, a referral that may lead to a SAR.
- **Time per review and volumes:** not found in a primary source.
- **Where a typed-prompt assistant fails:**
  - **Name confusion:** the same name can belong to many people, and a generic assistant cannot resolve which one is meant against a dated, cited source.
  - **Multi-hop ownership:** company -> holding company -> beneficial owner -> sanctioned relative needs registry data the assistant does not have.
  - **Invented sources:** a made-up source makes the discount rationale unusable.
  - **No audit record:** Wolfsberg asks for consistent, timely investigation of hits, and there is nothing to show how a hit was handled.
- **Example questions:**
  1. "Screen [company] and its directors and 25%+ owners against OFAC, UK and UN lists and adverse media from the last 3 years. For each hit, show why it is or isn't the same person."
  2. "Map [company]'s ownership chain to the ultimate beneficial owners using registry data, and flag any link to an offshore entity in the ICIJ Offshore Leaks data."
  3. "Which high-risk clients are due for periodic review in the next 30 days and have had new negative news since their last review?"

## 3. Credit risk analyst (corporate / counterparty)

**What firms ask for.**
- **Goldman Sachs** (via search extracts):
  - "fundamental counterparty analysis", recommending "an internal risk rating" and credit limits ([GS Dallas](https://higher.gs.com/roles/188687))
  - "ongoing surveillance and monitoring of an assigned portfolio of counterparties, escalating potential risks" ([GS SLC](https://higher.gs.com/roles/174809))
  - monitoring based on "market indicators, rating agency commentary and counterparty surveillance" ([The Muse](https://www.themuse.com/jobs/goldmansachs/risk-credit-risk-financial-institutions-associate-slc))
- **European banks:** postings cover annual reviews, renewals, amendments and waivers, proposing ratings and limits to committee, flagging "early warning signals", and producing watchlist reports ([BNP Paribas](https://group.bnpparibas/en/careers/job-offer/credit-analyst-6), [Société Générale](https://careers.societegenerale.com/en/job-offers/lead-credit-analyst-corporates-23000PWO-en), [Bank ABC](https://europecareers.bank-abc.com/jobs/4115197-credit-analyst)).
- **EU rules:** the [EBA loan origination and monitoring guidelines](https://www.eba.europa.eu/regulation-and-policy/credit-risk/guidelines-on-loan-origination-and-monitoring) (EBA/GL/2020/06, in force since 30 Jun 2021) set expectations for ongoing credit monitoring, including early-warning indicators and watchlists ([McCann FitzGerald summary](https://mccannfitzgerald.com/knowledge/financial-services-regulation/eba-guidelines-on-loan-origination-and-monitoring)).

| Tier | Task | Cron? |
|---|---|---|
| Routine | Watch market signals (CDS, equity, rating actions) and news for the counterparties in the portfolio | **Yes** |
| Routine | Check covenants against new financials | **Yes** (each reporting date) |
| Mid | Credit memo for a new deal, limit increase or waiver | No |
| Mid | Downgrade and watchlist proposal after a negative event | Triggered |
| Long | Annual credit review and re-rating of each counterparty, against a deadline | **Yes** |
| Long | Portfolio and sector reviews | **Yes** (quarterly) |

- **Inputs:** financial statements and filings, rating-agency actions, market data, news, internal exposure and limit systems, covenant terms.
- **Outputs:** credit memo, internal rating, limit recommendation, watchlist entry, escalation.
- **Time per review:** not found.
- **Where a typed-prompt assistant fails:**
  - **Wrong numbers from filings:** in the FinanceBench study, GPT-4-Turbo with retrieval answered wrongly or refused 81% of questions about public-company filings ([arXiv 2311.11944](https://web3.arxiv.org/abs/2311.11944), [Patronus press release](https://prnewswire.com/news-releases/patronus-ai-launches-industry-first-llm-benchmark-for-finance-to-address-hallucinations-301990858.html)).
  - **Stale data:** without a live feed it misses recent rating actions.
- **Example questions:**
  1. "For every counterparty with an annual review due this quarter, summarise rating actions, covenant headroom and material news since the last review, with sources."
  2. "Which counterparties' parent companies or guarantors had a downgrade or a going-concern warning in the last 30 days?"
  3. "Draft the 'recent developments' section of the credit memo for [company], citing only filings and dated news."

## 4. Operational risk analyst

**What the rules say.** The Basel Committee's revised operational-risk principles (2021) name the standard tools: risk and control self-assessments (RCSAs), internal loss data, scenario analysis, external data, and key risk indicators (KRIs) ([BCBS d515](https://www.bis.org/bcbs/publ/d515.pdf), [FSI summary](https://bis.org/fsi/fsisummaries/psmor.htm)).

**What firms ask for.** Postings cover:
- administering the RCSA and risk register, and control testing ([Paylocity posting](https://recruiting.paylocity.com/Recruiting/Jobs/Details/3227195))
- analysing loss events and KRIs, and investigating risk events ([Bank ABC](https://europecareers.bank-abc.com/jobs/7742074-operational-risk-analyst))
- root cause analysis and tracking remediation ([Kroo](https://apply.workable.com/kroo/jobs/view/47FA06D604.md))

I found no Barclays, Citi or HSBC operational-risk posting in search results.

| Tier | Task | Cron? |
|---|---|---|
| Routine | Log and classify loss and incident events | No |
| Routine | Refresh KRIs and flag breaches of thresholds | **Yes** (monthly) |
| Mid | Root cause analysis of an incident and remediation memo | No |
| Mid | Compare external loss events (peer enforcement actions, fines) with our own controls | **Yes** (weekly scan) |
| Long | Annual RCSA cycle, control testing, scenario analysis | **Yes** |

- **Inputs:** internal loss database, incident tickets, control test results, external loss data (regulator enforcement actions, news), KRIs.
- **Outputs:** RCSA ratings, KRI dashboard, incident report, remediation plan, MI/board report.
- **Time spent:** not found.
- **Where a typed-prompt assistant fails:**
  - It cannot pull a current, complete list of peer enforcement actions.
  - It may make up details of fines.
  - It cannot link an external event to the firm's own control library.
- **Example questions:**
  1. "List OCC, Fed and FDIC enforcement actions in the last 6 months that cite third-party or BSA/AML control failures, and map each one to our matching control."
  2. "Which KRIs breached amber or red this month, and which past loss events share the same root cause?"
  3. "Summarise peer banks' operational-risk losses disclosed in their latest annual reports, with page citations."

## 5. Market / news surveillance and early-warning analyst

Here this means monitoring news and market signals for early signs of trouble across a portfolio of clients, counterparties or vendors. It is not trade surveillance.

**What firms ask for.**
- An Indian private bank's early-warning analyst role "proactively monitors triggers to identify incipient signs of stress" ([iimjobs](https://iimjobs.com/j/analyst-early-warning-signals-bank-2-7-yrs-1112908)).
- A JPMorgan credit monitoring analyst checks borrowers for covenant breaches ([The Muse](https://www.themuse.com/jobs/jpmorganchase/credit-monitoring-analyst)).
- A JPMorgan third-party analyst researches "current news and other intelligence to identify emerging threats" (search extract, [The Muse](https://themuse.com/jobs/jpmorganchase/sr-associate-third-party-risk-analyst-corporate-third-party-oversight)).
- Crisil describes sharing alerts "within 24 hours of a material credit impacting event" ([Crisil](https://coalitiongreenwichuat.crisil.com/content/integral-iq/en/homepage/what-we-do/credit-risk-services/credit-portfolio-monitoring.html)). S&P Global describes moving from periodic reviews to continuous early-warning monitoring ([S&P Global](https://www.spglobal.com/market-intelligence/en/news-insights/research/2026/04/modernizing-end-to-end-credit-risk-management)). Both are vendor material.

| Tier | Task | Cron? |
|---|---|---|
| Routine | Run the daily news and market sweep over the watched entity list; remove duplicates; score relevance | **Yes** (hourly/daily) |
| Routine | Route each alert to its owner (credit, TPRM, KYC) | **Yes** |
| Mid | Investigate a cluster of signals (e.g. supplier strike plus downgrade plus lawsuit) and write a short note | No |
| Long | Tune trigger thresholds and review missed events | **Yes** (quarterly) |

- **Inputs:** news feeds (GDELT is a free option), regulator releases, court dockets, market data, the watched entity list and its corporate hierarchy.
- **Outputs:** alert, triage note, escalation, watchlist change.
- **Volumes:** not found.
- **Where a typed-prompt assistant fails:**
  - It cannot run on a schedule at all.
  - Its knowledge has a training cut-off, so it is stale.
  - It does not expand an entity into its subsidiaries and executives, so news about a subsidiary is missed.
- **Example questions:**
  1. "What happened in the last 24 hours to any entity on the watchlist or its subsidiaries or named executives? Rank by severity and cite each article."
  2. "Has any watched company appeared in a new SEC litigation release, OCC/FDIC enforcement action or sanctions designation this week?"
  3. "Show every negative-tone news cluster this month about suppliers in [country], grouped by event."

## 6. M&A / transaction diligence (Big Four)

**What the firms offer.**
- **PwC** financial due diligence covers quality of earnings, assets, net working capital and cash flow, plus help with working capital targets and earnouts ([PwC](https://www.pwc.com/us/en/services/consulting/deals/joint-ventures-alliances/financial-due-diligence.html)).
- **KPMG** integrity due diligence covers "shareholding/ownership structure of an organisation, key personnel, litigations, market reputation, regulatory non-compliance, adverse media, wilful defaults" ([KPMG India](https://kpmg.com/in/en/services/advisory/consulting/risk-advisory/forensic-managed-services/integrity-due-diligence.html)).
- **EY** integrity diligence covers background analysis on key executives and counterparties, using sanctions lists, open sources and interviews ([EY transaction forensics](https://ey.com/en_us/services/assurance/transaction-forensics), [EY board article](https://www.ey.com/en_sg/board-matters/how-boards-can-manage-integrity-risks-in-m-and-as-and-investments)).
- **Deloitte:** I did not find its diligence service page in search.

| Tier | Task | Cron? |
|---|---|---|
| Routine | Data-room indexing; extract figures into QoE and working-capital schedules | No (per deal) |
| Mid | Integrity and background check on the target, its owners and management: litigation, sanctions, adverse media, regulatory history | No |
| Mid | Red-flag memo for the deal team | No |
| Long | Post-signing monitoring of the target for new litigation, news or sanctions until close | **Yes** (daily until close) |

- **Inputs:** data-room documents, financial statements, registries, court records, sanctions lists, news, interviews.
- **Outputs:** QoE report, net debt and working-capital analysis, red-flag memo, integrity due diligence report.
- **Effort split:** one practitioner guide estimates QoE at about 30% of buy-side financial diligence effort and working capital at about 15% ([search summary](https://www.crowe.com/uk/insights/financial-due-diligence-process); a practitioner estimate, not firm data). Hours per deal: not found.
- **Where a typed-prompt assistant fails:** made-up citations in client deliverables. Deloitte Australia partly refunded a government contract (reported at about AU$440,000) after its report contained a fabricated court quote and references to non-existent reports. The revised version disclosed use of a GPT-4o based tool chain ([AP via CTV](https://www.ctvnews.ca/business/article/deloitte-to-partially-refund-australian-government-for-report-with-apparent-ai-generated-errors/), [Fortune](https://fortune.com/2025/10/07/deloitte-ai-australia-government-report-hallucinations-technology-290000-refund/), [The Register](https://www.theregister.com/2025/10/06/deloitte_ai_report_australia/)).
- **Example questions:**
  1. "Build a red-flag table for [target]: litigation, regulatory actions, sanctions links and adverse media for the company, its subsidiaries and named executives, with a source for every row."
  2. "Which of [target]'s top 10 customers or suppliers are sanctioned, insolvent, or in litigation with the target?"
  3. "Between signing and close, alert me to any new lawsuit, enforcement action or negative news about [target] or its directors."

## 7. Compliance L1 alert triage (transaction monitoring / sanctions screening)

**What the work is.** The L1 analyst works out why an alert fired, gathers basic client context, checks it against known false-positive patterns, and either closes it with a written reason or escalates it to L2. L2 does the investigation and makes the SAR decision ([Built In posting](https://builtin.com/job/aml-transaction-monitoring-analyst/9434315), [Randstad L1 posting](https://randstad.in/jobs/fraud-analyst_noida_1f0ce115-e950-4b5f-a7a4-4c7a9e5f0710)).

**Hard deadline.** A bank must file a SAR within 30 calendar days of first detecting the facts. It can extend to 60 days if no suspect has been identified ([31 CFR 1020.320](https://www.ecfr.gov/current/title-31/subtitle-B/chapter-X/part-1020/subpart-C/section-1020.320)). Continuing-activity timing is set by guidance, not the regulation ([FinCEN SAR FAQs, Oct 2025](https://www.fincen.gov/system/files/2025-10/SAR-FAQs-October-2025.pdf)).

**Volumes.** A SWIFT Institute working paper (2021) puts false-positive rates for transaction-monitoring alerts at "c.70-95%" and alert-to-STR conversion at 2-10% ([SWIFT](https://swift.com/swift-resource/252235/download); figure taken from the search extract, full paper not read). Vendor figures of 95-98% exist but come from parties selling alternatives. Alerts per analyst per day: not found.

| Tier | Task | Cron? |
|---|---|---|
| Routine | Gather context for each alert (KYC profile, past alerts, counterparties, news) and write a disposition | **Yes** (pre-fill each new alert) |
| Routine | Clear sanctions-screening name hits | **Yes** |
| Mid | Escalation write-up for L2 | No |
| Long | QA sampling of closed alerts; threshold tuning; feedback on false-positive patterns | **Yes** (monthly) |

- **Inputs:** alert queue and case system, transactions, KYC file, sanctions lists, adverse media.
- **Outputs:** closure with rationale, escalation, input to a SAR referral, QA evidence.
- **Where a typed-prompt assistant fails:**
  - **No case access:** it cannot read the case system.
  - **No reproducible record:** it does not leave a reproducible rationale, so an examiner cannot see why an alert was closed.
  - **No decision authority:** it should not make the close decision without a named human. FINRA's 2026 oversight report expects firms to have procedures that catch hallucinations and to keep human oversight ([FINRA](https://finra.org/rules-guidance/guidance/reports/2026-finra-annual-regulatory-oversight-report/gen-ai)).
- **Example questions:**
  1. "For alert #123, summarise the customer's expected activity, the transactions that fired the rule, and any adverse media or sanctions link for the counterparties. Recommend close or escalate, with reasons and sources."
  2. "Which open sanctions-screening hits today are likely false positives because the date of birth, nationality or address don't match? Show the evidence for each."
  3. "Group this week's closed alerts by false-positive reason so we can propose rule tuning."

---

## 8. Where generic AI assistants fail: public evidence

| Failure | Evidence | Strength |
|---|---|---|
| **Hallucinated facts and citations** | *Mata v. Avianca* (S.D.N.Y., 22 Jun 2023): lawyers fined $5,000 for filing ChatGPT-invented cases ([order](https://law.justia.com/cases/federal/district-courts/new-york/nysdce/1:2022cv01461/575368/54)). Deloitte Australia refund over fabricated quotes and references ([AP/CTV](https://www.ctvnews.ca/business/article/deloitte-to-partially-refund-australian-government-for-report-with-apparent-ai-generated-errors/)). Stanford study: the legal AI tools Lexis+ AI and Westlaw hallucinated on 17%-33% of queries; general chatbots did worse in earlier work ([Stanford HAI](https://hai.stanford.edu/news/ai-trial-legal-models-hallucinate-1-out-6-queries), [paper](https://law.stanford.edu/publications/hallucination-free/)). | Strong (court record, wire reporting, peer-reviewed) |
| **Wrong answers on financial documents** | FinanceBench: GPT-4-Turbo with retrieval answered wrongly or refused 81% of 150 sampled questions about SEC filings ([arXiv](https://web3.arxiv.org/abs/2311.11944)). | Strong (public benchmark; 2023 models) |
| **Regulators expect accuracy controls and human oversight** | FINRA's 2026 report defines hallucinations, including "misinterpretation of rules or policies, or inaccurate client or market data", and expects procedures to catch them ([FINRA](https://finra.org/rules-guidance/guidance/reports/2026-finra-annual-regulatory-oversight-report/gen-ai)). FINRA Notice 24-09 says existing rules apply to GenAI ([FINRA](https://www.finra.org/rules-guidance/notices/24-09)). The US Treasury's Dec 2024 report lists hallucinations and explainability among AI risks ([Treasury](https://home.treasury.gov/system/files/136/Artificial-Intelligence-in-Financial-Services.pdf)). | Strong (primary regulator text) |
| **Companies are liable for what their AI says** | *Moffatt v. Air Canada*, 2024 BCCRT 149: the airline was held liable for its chatbot's wrong answer; "did not take reasonable care to ensure its chatbot was accurate" ([decision](https://decisions.civilresolutionbc.ca/crt/crtd/en/525448/1/document.do), [ABA](https://www.americanbar.org/groups/business_law/resources/business-law-today/2024-february/bc-tribunal-confirms-companies-remain-liable-information-provided-ai-chatbot/)). | Strong (tribunal decision; not financial services) |
| **No audit trail / no human sign-off** | EU AI Act: creditworthiness scoring of individuals is high-risk (Annex III 5(b)), with automatic logging (Art. 12) and human oversight (Art. 14) ([EBA letter](https://www.eba.europa.eu/sites/default/files/2025-11/2019d1b5-59f8-4149-ad3b-23cfcd4388a1/EBA%20Chair%20letter%20to%20Mr%20Berrigan%20and%20Mr%20Viola%20on%20outcome%20of%20EBA%E2%80%99s%20AI%20Act%20mapping%20exercise.pdf), [Bundesnetzagentur](https://bundesnetzagentur.de/EN/Areas/Digitalisation/AI/09_HighRisk/start.html)). TPRM guidance expects documented monitoring and board reporting ([FR 2023-12340](https://www.govinfo.gov/content/pkg/FR-2023-06-09/html/2023-12340.htm)). Bank of England/FCA 2026 survey: firms rely on vendor assurance (81%) more than their own knowledge (24%) for third-party AI ([BoE](https://www.bankofengland.co.uk/report/2026/artificial-intelligence-in-uk-financial-services-2026)). | Medium (these are requirements; I found no public enforcement case about a missing AI audit trail) |
| **Stale facts** | FINRA lists "inaccurate client or market data" as a hallucination type (above). I found no public incident that specifically blames a training cut-off for a risk decision. | Weak (inferred) |
| **Missed multi-hop links** (company -> subsidiary -> executive -> lawsuit) | I found no public incident report. FinanceBench and the Stanford work show errors rise when an answer needs evidence the model has to find and combine. | Weak (inferred, not documented as an incident) |

---

## 9. Free public datasets for a demo

"Free" here means no fee and no contact email needed to download. Check licence fit before shipping anything commercial.

| Dataset | URL | Size | Licence | Format | Notes |
|---|---|---|---|---|---|
| **OFAC SDN and consolidated lists** | [sanctionslist.ofac.treas.gov](https://sanctionslist.ofac.treas.gov/Home/static/sdn.html) | not stated | US government work (no licence page found; federal works are generally not copyrighted) | XML, advanced XML, CSV, fixed-width, PDF, delta files | No sign-up. PIP/DEL formats were retired in Sep 2023 ([OFAC](https://ofac.treasury.gov/other-ofac-sanctions-lists)). |
| **UK Sanctions List (FCDO)** | [GOV.UK](https://www.gov.uk/government/publications/the-uk-sanctions-list) | not stated | Licence not confirmed in sources (GOV.UK pages usually use OGL; check) | CSV, XML, ODS, ODT, HTML, TXT, PDF | Single UK list since 28 Jan 2026. |
| **GDELT 2.0 (events + Global Knowledge Graph)** | [gdeltproject.org/data.html](https://www.gdeltproject.org/data.html) | The 2015 GKG alone was over 2.5 TB; total now larger | "Unlimited and unrestricted use ... academic, commercial, or governmental ... without fee"; citation and link required ([About](https://www.gdeltproject.org/about.html)) | CSV every 15 min; also Google BigQuery | Best free news feed for adverse media and early warning. |
| **OpenSanctions (default collection)** | [opensanctions.org/datasets/default](https://www.opensanctions.org/datasets/default/) | 3,970,991 entities (1,256,573 targets) from 507 sources; e.g. targets.simple.csv 461.61 MB, entities.ftm.json 2.44 GB (14 Dec 2026) | **CC BY-NC 4.0.** Free only for non-commercial use. Compliance screening and any use inside a for-profit business need a paid licence ([exemption](https://www.opensanctions.org/docs/commercial/exemption/), [licensing](https://www.opensanctions.org/licensing/)) | FtM JSON, CSV, nested JSON, Senzing | No login for non-commercial bulk download ([bulk docs](https://www.opensanctions.org/docs/bulk/)). **A commercial product demo likely needs a licence.** |
| **ICIJ Offshore Leaks** | [offshoreleaks.icij.org/pages/database](https://offshoreleaks.icij.org/pages/database) | More than 810,000 offshore entities; file size not stated | Database ODbL 1.0; contents CC BY-SA 3.0; must cite ICIJ | Zip of CSVs (nodes + relationships); Neo4j 4/5 dumps | Good for multi-hop ownership demos. Share-alike applies to derived databases. |
| **GLEIF LEI + Level 2 "who owns whom"** | [gleif.org concatenated files](https://www.gleif.org/en/lei-data/gleif-concatenated-file/download-the-concatenated-file) | Relationship file about 626,000 records / 33.45 MB (Dec 2025 listing) | Free; governed by GLEIF LEI Data Terms of Use (I did not confirm a CC0 statement) | XML/CSV concatenated and golden-copy files | Parent/ultimate-parent links for KYB. |
| **UK Companies House PSC snapshot** | [download.companieshouse.gov.uk/en_pscdata.html](https://download.companieshouse.gov.uk/en_pscdata.html) | not stated; updated daily | Free; licence terms not confirmed in sources | JSON | Beneficial owners of UK companies. It contains personal data, so use it carefully in a demo. |
| **OCC enforcement actions** | [apps.occ.gov/EASearch](https://apps.occ.gov/EASearch) | All public actions since Aug 1989 | US government work | Searchable; spreadsheet listing ([OCC](https://www.occ.treas.gov/topics/laws-and-regulations/enforcement-actions/index-enforcement-actions.html)) | Subject-matter tags since 2012. Not guaranteed complete. |
| **FDIC enforcement decisions and orders** | [FDIC ED&O](https://fdic.gov/about/transparency-accountability-legal-matters) | Monthly releases (e.g. 22 orders in Mar 2026) | US government work | PDFs + search | Not guaranteed complete. |
| **CFPB complaint database** | [consumerfinance.gov](https://www.consumerfinance.gov/data-research/consumer-complaints/) | about 2.19M records as of a 2023 snapshot; now larger | "Freely available for anyone to use" | CSV zip, API | Narratives no longer published since Aug 2026. |
| **SEC litigation releases** | [sec.gov litigation releases](https://www.sec.gov/litigation/litreleases) | not stated | US government work | HTML, RSS | **Caveat:** the SEC's fair-access policy asks automated clients to declare a User-Agent, and its sample format includes a contact email ([SEC](https://www.sec.gov/os/accessing-edgar-data)). Scripted access to sec.gov, including EDGAR, therefore **fails** the no-email requirement. Manual download is fine. |

**Best two for a commercial demo:** GDELT (commercial use explicitly allowed, citation only) and the OFAC SDN list (US government data, no sign-up). OpenSanctions is the richest sanctions/PEP source, but CC BY-NC makes it unsuitable for a for-profit demo without a licence.

---

## Sources

Regulation and guidance
- OCC Bulletin 2023-17: https://www.occ.gov/news-issuances/bulletins/2023/bulletin-2023-17.html
- Interagency TPRM guidance, full text: https://www.govinfo.gov/content/pkg/FR-2023-06-09/html/2023-12340.htm
- OCC Bulletin 2026-46 (proposed TPRM replacement): https://occ.gov/news-issuances/bulletins/2026/bulletin-2026-46.html
- SR 26-2 model risk: https://www.federalreserve.gov/supervisionreg/srletters/sr2602.htm
- FinCEN CDD final rule (2016): https://www.federalregister.gov/documents/2016/05/11/2016-10567/customer-due-diligence-requirements-for-financial-institutions
- FinCEN CDD FAQs (2026): https://www.fincen.gov/system/files/2026-05/CDD-Rule-Consolidated-FAQs.pdf
- 31 CFR 1020.320 (SAR): https://www.ecfr.gov/current/title-31/subtitle-B/chapter-X/part-1020/subpart-C/section-1020.320
- FATF Recommendations: https://www.fatf-gafi.org/content/dam/fatf-gafi/recommendations/FATF%20Recommendations%202012.pdf.coredownload.inline.pdf
- Wolfsberg negative news FAQs: https://wolfsberg-group.org/resources/20/118
- EBA outsourcing guidelines: https://www.eba.europa.eu/regulation-and-policy/internal-governance/guidelines-on-outsourcing-arrangements
- EBA loan origination and monitoring: https://www.eba.europa.eu/regulation-and-policy/credit-risk/guidelines-on-loan-origination-and-monitoring
- BCBS operational risk principles (2021): https://www.bis.org/bcbs/publ/d515.pdf
- FINRA 2026 oversight report, GenAI: https://finra.org/rules-guidance/guidance/reports/2026-finra-annual-regulatory-oversight-report/gen-ai
- FINRA Notice 24-09: https://www.finra.org/rules-guidance/notices/24-09
- US Treasury, AI in Financial Services (Dec 2024): https://home.treasury.gov/system/files/136/Artificial-Intelligence-in-Financial-Services.pdf
- Bank of England/FCA AI survey 2026: https://www.bankofengland.co.uk/report/2026/artificial-intelligence-in-uk-financial-services-2026

Firm sources
- JPMorgan Chase FY2025 10-K: https://www.sec.gov/Archives/edgar/data/19617/000162828026008131/jpm-20251231.htm
- Job postings: Citi, HSBC, Barclays, JPMorgan, Goldman Sachs, BNP Paribas, Société Générale, as linked inline
- PwC FDD: https://www.pwc.com/us/en/services/consulting/deals/joint-ventures-alliances/financial-due-diligence.html
- KPMG integrity due diligence: https://kpmg.com/in/en/services/advisory/consulting/risk-advisory/forensic-managed-services/integrity-due-diligence.html
- EY transaction forensics: https://ey.com/en_us/services/assurance/transaction-forensics

AI failure evidence
- Mata v. Avianca order: https://law.justia.com/cases/federal/district-courts/new-york/nysdce/1:2022cv01461/575368/54
- Deloitte Australia refund: https://www.ctvnews.ca/business/article/deloitte-to-partially-refund-australian-government-for-report-with-apparent-ai-generated-errors/
- Stanford legal AI hallucination study: https://law.stanford.edu/publications/hallucination-free/
- FinanceBench: https://web3.arxiv.org/abs/2311.11944
- Moffatt v. Air Canada: https://decisions.civilresolutionbc.ca/crt/crtd/en/525448/1/document.do

Datasets
- OpenSanctions licensing: https://www.opensanctions.org/licensing/ and https://www.opensanctions.org/datasets/default/
- GDELT terms: https://www.gdeltproject.org/about.html
- OFAC SDN: https://sanctionslist.ofac.treas.gov/Home/static/sdn.html
- ICIJ Offshore Leaks: https://offshoreleaks.icij.org/pages/database
- GLEIF: https://www.gleif.org/en/lei-data/gleif-concatenated-file/download-the-concatenated-file
- SEC fair access: https://www.sec.gov/os/accessing-edgar-data
