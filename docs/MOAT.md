# Provenant Competitive Moat & Honest Gap Analysis

Research date: 15 December 2026.

Every Provenant claim below comes from local source code in `src/provenant/` and measured outputs in `results/`. Every competitor claim comes from official vendor pages, documentation, or repositories checked on 15 December 2026 and cited by URL. Where a vendor does not publish pricing or a specific control, this document states that plainly rather than guessing.

---

## 1. Executive Summary: What Provenant's Moat Actually Is

Provenant's moat is **not** higher raw question-answering accuracy on public facts. On 500 held-out MultiHop-RAG news questions (`results/metrics.json`), Provenant scores `57.6%` official accuracy against `50.6%` for plain vector RAG (`+7.0` points, 95% CI `+2.6` to `+11.4`). That is **statistically tied** with reranked vector RAG at `56.8%` (`+0.8` points, 95% CI `-3.2` to `+4.8`). In our blind analyst test (`results/personas/scorecard.md`), plain Claude Opus and Fable answered `16/18` gold questions correctly on famous 2023 events. Neither used tools (`docs/PREMORTEM.md`, cause 1).

Instead, Provenant occupies an architectural position that none of the three competing categories combine in one package. The categories are vertical legal/finance AI suites, runtime LLM guardrail tools, and GraphRAG libraries:

1. **Zero-LLM-API-key verification engine** ("your AI is the fuel; Provenant is the engine"). Provenant runs locally over MCP (26 tools in `src/provenant/mcp_server.py` and `src/provenant/mcp_ontology.py`) or CLI (`src/provenant/cli.py`). It calls **0 LLM tokens** inside its own pipeline (`harness.py`, `governance.py`, `screening.py`, `audit.py`, `ontology/`). It sends no firm data to a third-party SaaS model vendor.
2. **Pre-generation structural abstention (`0` tokens).** `check_answerable` in `retriever.py` verifies graph connectivity before the LLM drafts a word. In `results/metrics.json`, `null_query` accuracy is `100.0%` (`53/53`). In `results/personas/scorecard.md`, Provenant hallucinated `0/6` unanswerable analyst tasks vs `1/6` for plain Claude Sonnet, Opus, and Fable.
3. **Deterministic machine-checked citations.** `citation_report` / `check_citations` (`generator.py`, `harness.py`) checks that every `[n]` exists in the evidence packet. It also checks the claimed terms and numbers, with no LLM judge. Provenant achieved `100.0%` citation integrity on 500 MultiHop-RAG queries (vs `97.8%` with 6 errors for reranked RAG). It got `60/60` machine-verified citations on the brutal suite (`results/brutal/scorecard.json`, vs `0/60` for plain models). It got `22/24` (Haiku) to `24/24` (Sonnet) on analyst persona tasks (`results/personas/scorecard.json`, vs `0/24` for plain models).
4. **Monotone, fail-closed regulatory rule engine** (`POL-001..050`). Fifty deterministic rules across 17 packs (`src/provenant/governance.py`, `src/provenant/packs/`, `docs/POLICY_PACKS.md`) check graph structure and sanctions hits. They check aggregated ownership (OFAC 50% rule, EU AMLR 25% threshold), stale/superseded facts, and unsupported figures. They also check PII leakage and single-publisher bias. Each rule carries its official regulatory citation. On the brutal suite (`results/brutal/scorecard.json`), Provenant halted when required in `8/10` (Haiku) and `9/10` (Sonnet) cases. Plain Sonnet and Opus halted in `1/10` cases. Plain Fable halted in `2/10`.
5. **Human-only disposition lock + SHA-256 hash-chained audit trail.** An AI host cannot record a disposition (`_AI_REVIEWER` guard in `harness.py` and `ontology/model.py`). Humans decide in the React/FastAPI Decision Inbox. Every packet, rule trigger, and human rationale appends to a file-locked SHA-256 chain (`src/provenant/audit.py`). A2A handoffs carry HMAC-SHA256 signatures (`harness.py`). They pass `36/36` red-team checks (`results/brutal_redteam_report.md`).
6. **Temporal versioning + FIBO-grounded Entity 360.** HydraDB/SelfGraph tracks `current` vs retired edges and `as_of` point-in-time reads (`governance.temporal_alerts`, `POL-005`, `POL-014`, `POL-019`). The system exposes them via a zero-LLM FIBO/OMG Commons object model and JSON-LD + PROV-O export (`src/provenant/ontology/`, `docs/ONTOLOGY.md`).

At the same time, Provenant trails commercial vendors sharply on several measures. Query latency is `25.3 s` cold median in a `20`-question retrieval probe, and `117.0 s` p50 on the 500-question benchmark. `SpacyExtractor` NER/lemma heuristics limit extraction depth. It also lacks enterprise trust certifications (no SOC 2 / ISO 27001 yet) and proprietary corpus connectors. Commercial traction is zero (no named enterprise customers or design partners today).

---

## 2. Competitor Landscape Matrix

| System | Category | Deployment & Pricing Model | Citation Verification | Deterministic Risk Rules & Human Gate | Pre-Gen Abstention Gate | Temporal Fact Versioning | Tamper-Evident Audit Chain |
|---|---|---|---|---|---|---|---|
| **Provenant** | Verified graph + compliance harness (MCP / CLI) | OSS core (local/Docker, `$0` LLM spend in engine); Team `$299/seat/mo` & VPC annual license are unvalidated assumptions (`GTM.md`) | Deterministic string/number/ID check (`check_citations`); `100%` integrity (`metrics.json`), `60/60` brutal (`scorecard.json`) | **50** built-in rules (`POL-001..050`) + `POL-1xx` custom, monotone, fail-closed, AI cannot self-approve (`_AI_REVIEWER`) | **Yes** (`check_answerable` at `0` LLM tokens before drafting) | **Yes** (`current` vs superseded edges, `as_of` queries, `POL-005`/`014`/`019`) | **Yes** (`artifacts/decision_audit.jsonl` SHA-256 chain + HMAC A2A handoffs; tail needs external anchor) |
| **Harvey AI** | Vertical Legal AI | Managed cloud SaaS; quote-only enterprise contracts (averages several hundred `$/user/mo`, multi-seat minimums) | Inline links to Vault docs / licensed legal DBs; attorney verification remains mandatory | Workflow agents & firm playbooks; no public deterministic compliance rule engine blocking release | No structural pre-generation graph gate published | Document/DMS versioning; no native fact-level supersession graph | Enterprise audit logs (SOC 2 Type II, ISO 27001/27701/42001) |
| **Hebbia (Matrix)** | Vertical Finance / Diligence AI | Managed cloud / dedicated tenant; quote-only annual seats (market estimates `$3k–$15k+/seat/yr`) | Cell-level clickable citations into VDRs, filings, FactSet/CapIQ/PitchBook | Multi-agent table extraction & exception review; no deterministic regulatory gate | No structural pre-generation graph gate published | Time-series/filing comparison in Matrix; no native edge-supersession graph | Datadog session/turn tracing, SOC 2 Type II, ISO 42001; no local hash-chained sign-off log |
| **Thomson Reuters CoCounsel** | Vertical Legal & Tax AI | Vendor-hosted cloud SaaS; modular quote-based tiers (entry tiers ~`$340+/mo`, bundled legal higher) | Grounded in Westlaw & Practical Law; **Deep Research Verify** + **KeyCite** good-law flags | Legal workflow playbooks; attorney verification required; no customer-programmable deterministic risk gate | No published pre-generation graph gate | KeyCite tracks case treatment / overruling over time (legal domain only) | Enterprise SaaS logs; no cryptographic hash chain exported to customer |
| **Lexis+ AI / Protégé** | Vertical Legal AI | Vendor-hosted cloud SaaS + BYOK/regional residency; quote-based add-on to Lexis+ | **Shepard's Verify** & Citation Trust Markers cross-check against Shepard's database | Legal drafting/shepardizing workflows; attorney retains verification duty | No published pre-generation graph gate | Shepard's tracks subsequent appellate treatment (legal domain only) | SOC 2 Type II, ISO 27001 via SafeBase Trust Center; no customer-verifiable SHA-256 chain |
| **Guardrails AI** | Open-core LLM Guardrail Framework | Apache 2.0 Python + Hub validators (`$0`); Pro/Enterprise managed hosting & dashboards (custom quote) | Hub validators (e.g., NLI/embedding/LLM hallucination checks), not graph-path verified | Programmable `Guard` validators (`reask`/`fix`/`filter`/`exception`), but **no** financial/sanctions/TPRM rule packs or human-only inbox | Post-generation or input screening; no graph-connectivity abstention | **No** (stateless per-call validation) | Enterprise observability/logging dashboards; no built-in SHA-256 hash chain |
| **NVIDIA NeMo Guardrails** | Open-source Guardrail Toolkit / Microservice | Apache 2.0 Python/Docker/K8s Helm; NVIDIA AI Enterprise / NIM for production NIM classifiers | `self check facts` / `self check hallucination` via LLM self-check or NIM models | Colang 1.0/2.0 flows + Python `@action` + regex/CEL; general safety/topic rails, not regulatory compliance packs | Colang can route to refusal/fallback after rail triggers, not graph answerability | **No** | Verbose/structured logs + OpenTelemetry `trace_id`/`span_id`; no hash-chained human sign-off ledger |
| **Lakera (Check Point)** | Runtime AI Security Firewall | Community SaaS (`$0`, `10k req/mo`, `8k` token cap); Enterprise custom quote (SaaS or K8s/Docker/air-gapped) | **No** (focuses on prompt injection, jailbreaks, PII/DLP, toxicity, not citation grounding) | Security/DLP/moderation policy screening (`<50 ms`); no domain risk rules or human decision inbox | Blocks unsafe/injected prompts; does not test evidence answerability | **No** | Enterprise audit logs, RBAC, SIEM (Splunk/Grafana); no decision-level hash chain |
| **Patronus AI** | Behavioral Research Lab (formerly LLM Eval) | Commercial eval API/platform (`Lynx`, `Glider`, `Percival`) **retired**; pivoted to simulation & training data (`patronus.ai`) | Historically `Lynx` LLM-as-judge (`FinanceBench` benchmark creator); commercial API no longer offered | Historically rubric judging (`Glider`); never a runtime deterministic compliance gate | **No** | **No** | N/A (commercial evaluation SaaS retired) |
| **Microsoft GraphRAG** | Open-source GraphRAG Library | MIT/OSS Python (`microsoft/graphrag`, maintenance mode); high LLM token cost to index & query | Community reports & `full_content` pointers back to entities/text units; no post-draft citation verifier | **No** | **No** | **No** (static corpus snapshot; incremental updates cause community drift) | **No** |
| **Neo4j GraphRAG** | Open-source GraphRAG Library + DB | OSS Python (`neo4j-graphrag`); Neo4j Community (free) or Aura/Enterprise DB | Cypher query outputs return subgraph/chunk lineage; no post-draft claim/number verification | **No** (retrieval library only) | **No** | Supports custom Cypher temporal patterns if engineered by user; not built in | Database/query logs; no built-in AI decision hash chain |
| **Vectara** | Managed Enterprise RAGaaS + HHEM | 30-day trial; SaaS from `$100k/yr`, VPC from `$250k/yr`, On-prem from `$500k/yr`; `HHEM-2.1-Open` on HF | **HHEM / Factual Consistency Score (`0.0–1.0`)** NLI classifier; no deterministic number/ID citation proof | Threshold gating on FCS (`enable_factual_consistency_score`); no domain compliance rules or human sign-off lock | Threshold fallback after generation; no pre-generation graph gate | **No** (standard hybrid/neural RAG) | Enterprise platform logs; no hash-chained regulatory disposition ledger |

---

## 3. Deep-Dive Comparison by Competitor Category

### A. Vertical Legal & Financial AI Workspaces

#### 1. Harvey AI
- **Official sources:** [`https://harvey.ai/platform`](https://harvey.ai/platform), [`https://harvey.ai/security`](https://harvey.ai/security)
- **What Harvey publishes:** An enterprise multi-model workspace comprising **Assistant**, **Vault**, **Knowledge**, and **Workflow Agents** / no-code workflow builder. **Vault** does bulk document review and shared spaces with iManage/SharePoint/Box/NetDocuments/Datasite connectors and Vault APIs. **Knowledge** holds licensed databases including LexisNexis/Wolters Kluwer. Security posture includes SOC 2 Type II, ISO 27001, ISO 27701, ISO 42001, and AIUC-1. It also has zero data retention, no training on customer data, regional residency, and a public SafeBase Trust Center. Pricing is quote-only, averaging several hundred dollars per user per month with multi-seat annual contracts.
- **Where Harvey wins:** Massive firm-scale DMS/VDR ingestion (up to tens of thousands of files per Vault). Harvey also has polished Microsoft Word integration and licensed legal knowledge bases. Its deep compliance certifications pass AmLaw IT procurement immediately.
- **Where Provenant differs:** Harvey is a closed, expensive SaaS platform that replaces the analyst's AI surface. It assumes probabilistic inline citations backed by mandatory human review. Provenant plugs into *existing* AI assistants (Claude, Codex, Copilot, local Ollama) with **zero vendor LLM custody**. It performs deterministic pre-generation abstention (`check_answerable`) and enforces fail-closed regulatory rules (`POL-001..050`). It also writes a locally verifiable SHA-256 audit chain.

#### 2. Hebbia (Matrix)
- **Official sources:** [`https://www.hebbia.com`](https://www.hebbia.com), [`https://www.hebbia.com/product`](https://www.hebbia.com/product), [`https://www.hebbia.com/security`](https://www.hebbia.com/security)
- **What Hebbia publishes:** **Matrix**, a multi-agent spreadsheet grid over unlimited documents, VDRs, and feeds. In Matrix, rows are documents and columns are questions. It also publishes **Max**, a conversational analyst agent. Hebbia integrates SharePoint, Box, Snowflake, FactSet, S&P Capital IQ, PitchBook, and Preqin, plus MCP/headless support. Security includes SOC 2 Type II, ISO/IEC 42001, zero model training on client data, and tenant isolation. It also has Datadog session/turn tracing. Pricing is demo-gated annual enterprise subscriptions (third-party market trackers estimate `$3,000–$15,000+` per seat/year).
- **Where Hebbia wins:** Parallelized multi-agent extraction across huge financial VDRs and institutional data feeds (PitchBook, Capital IQ). Its citations are clickable at the cell level.
- **Where Provenant differs:** Hebbia relies on heavy multi-LLM orchestration per cell. It focuses on research/extraction productivity rather than deterministic compliance gating. Provenant provides an open-source, self-hosted **temporal entity graph** (tracking CEO/ownership changes via superseded edges). It also provides deterministic sanctions/ownership math (`POL-021` OFAC 50% aggregation, `POL-022` 25% beneficial ownership). A mandatory human sign-off inbox blocks AI self-approval.

#### 3. Thomson Reuters CoCounsel
- **Official sources:** [`https://legal.thomsonreuters.com/en/products/cocounsel`](https://legal.thomsonreuters.com/en/products/cocounsel)
- **What Thomson Reuters publishes:** Agentic legal/tax workspace integrating **Deep Research**, **Deep Research Verify**, and **KeyCite**. It runs directly over proprietary **Westlaw** and **Practical Law** repositories. It ships as vendor-hosted cloud SaaS with Microsoft Word/DMS integrations. Pricing is modular and quote-based (entry *CoCounsel Essentials* tiers reported around `$340+/user/mo`; full Westlaw-backed legal suites higher).
- **Where CoCounsel wins:** Proprietary Westlaw primary law and KeyCite authority validation (flagging overruled/negative treatment). No open-source tool can replicate that without licensing Westlaw.
- **Where Provenant differs:** CoCounsel is locked to Thomson Reuters' cloud and legal corpus. Provenant is domain-agnostic across TPRM, KYC/KYB/AML, credit, and operational risk (`docs/RISK_ANALYST_USE_CASES.md`). It runs offline/local against a firm's own graph and watchlists. It enforces explicit machine-verified citation checks and deterministic policy packs with a tamper-evident audit chain.

#### 4. Lexis+ AI / Protégé
- **Official sources:** [`https://www.lexisnexis.com/en-us/products/lexis-plus-ai`](https://www.lexisnexis.com/en-us/products/lexis-plus-ai), [`https://www.lexisnexis.com`](https://www.lexisnexis.com) (Trust Center)
- **What LexisNexis publishes:** Conversational research, agentic drafting, matter vaults, Microsoft 365 (*Lexis Create+*), and **Shepard's Verify / Citation Trust Markers**. These markers validate citations against the proprietary Shepard's database. Security includes SOC 2 Type II, ISO 27001, zero training on customer data, regional hosting, and BYOK encryption. Sold as a quote-based enterprise add-on to Lexis+.
- **Where Lexis+ AI wins:** Authoritative Shepard's citator validation and primary/secondary legal corpus depth, plus global regional hosting and BYOK.
- **Where Provenant differs:** Same structural boundary as CoCounsel. Lexis+ AI verifies legal case citations against Shepard's inside LexisNexis's walled garden. Provenant verifies *arbitrary evidence-to-claim citations* (`[n]`) inside a firm's own multi-hop risk graph. It triggers regulatory rules (e.g., OCC 2023-17, DORA, OFAC 50% rule, GDPR Art. 22). It enforces human disposition sign-off before release.

---

### B. LLM Guardrails, Security & Evaluation Platforms

#### 5. Guardrails AI
- **Official sources:** [`https://www.guardrailsai.com/docs`](https://www.guardrailsai.com/docs), [`https://hub.guardrailsai.com`](https://hub.guardrailsai.com)
- **What Guardrails AI publishes:** Apache 2.0 Python `Guard` framework and **Guardrails Hub**. The Hub has `pip`-installable validators for PII via Presidio, toxicity, regex, SQL injection, and hallucination checks. The framework executes `reask`, `fix`, `filter`, or `exception`. Enterprise/Pro tiers add managed hosting, observability dashboards, and private validators (custom quote).
- **Where Guardrails AI wins:** Lightweight Python wrapper ergonomics, large community validator marketplace, and structured JSON output enforcement.
- **Where Provenant differs:** Guardrails AI validates *stateless I/O payloads* per LLM call. It has no knowledge graph, no pre-generation answerability check, and no temporal fact versioning. It has no OpenSanctions/ownership aggregation (`POL-007..010`, `POL-021..022`) and no FIBO entity cards. It has no human-only Decision Inbox backed by a SHA-256 audit chain.

#### 6. NVIDIA NeMo Guardrails
- **Official sources:** [`https://docs.nvidia.com/nemo/guardrails`](https://docs.nvidia.com/nemo/guardrails), [`https://github.com/NVIDIA-NeMo/Guardrails`](https://github.com/NVIDIA-NeMo/Guardrails)
- **What NVIDIA publishes:** Open-source Python library and containerized microservice (Docker / Kubernetes Helm, decoupled Actions Server). It uses **Colang** + YAML + Python `@action`s for topical, jailbreak, PII/regex/CEL, and RAG output rails (`self check facts`, `self check hallucination`). It has OpenTelemetry trace/span logging and optional NVIDIA NIM guardrail models.
- **Where NeMo Guardrails wins:** Battle-tested conversational state machine (Colang), GPU/NIM optimization (KV cache reuse), and Kubernetes microservice maturity. It also has native OpenTelemetry instrumentation.
- **Where Provenant differs:** NeMo's `self check facts` and `self check hallucination` rely on LLM self-checks or NIM classifiers. That is not deterministic graph traversal or exact numeric/term citation checks. NeMo ships no regulatory policy packs, no temporal graph, and no sanctions matching. It also has no human sign-off ledger that cryptographically locks out AI self-approval.

#### 7. Lakera (Lakera Guard / Check Point)
- **Official sources:** [`https://www.lakera.ai/lakera-guard`](https://www.lakera.ai/lakera-guard), [`https://platform.lakera.ai`](https://platform.lakera.ai)
- **What Lakera publishes:** Acquired by Check Point in late 2025. It delivers runtime AI security firewall (**AI Guardrails / Lakera Guard**) and **AI Agent Security** (discovering agents/MCP tools). It also delivers **AI Red Teaming** at **<50 ms** latency for prompt injection, jailbreaks, PII/DLP, malicious links, and toxicity. There is a free **Community** SaaS tier (`10,000` requests/mo, `8,000` token cap). The **Enterprise** custom quote adds self-hosted K8s/Docker/air-gapped, SSO/RBAC, and SIEM integrations.
- **Where Lakera wins:** Sub-50 ms runtime defense against prompt injection and jailbreaks. It also has mature Check Point enterprise security and SIEM integration. (Provenant's current `<untrusted_evidence>` XML fencing + regex redaction is structural hygiene, not a dedicated ML classifier firewall like Lakera.)
- **Where Provenant differs:** Lakera is an *inbound/outbound security firewall*. It does not retrieve evidence, check whether a graph can answer a question, or verify `[n]` citations against retrieved passages. It does not detect superseded CEOs/vendors or enforce financial/compliance disposition rules (`POL-001..050`). Lakera and Provenant are complementary rather than substitutes.

#### 8. Patronus AI
- **Official sources:** [`https://www.patronus.ai`](https://www.patronus.ai), [`https://docs.patronus.ai`](https://docs.patronus.ai)
- **What Patronus AI publishes:** Patronus AI created **FinanceBench** (`arXiv:2311.11944`) and open-weight evaluators like **Lynx** and **Glider**. But it **has officially retired its commercial LLM evaluation platform, evaluation APIs, SDKs, Lynx/Glider/Percival products, and docs portal**. It now pivots to a behavioral research lab focused on agent simulation environments and training data.
- **Where Patronus differs from Provenant:** Even before retiring its evaluation SaaS, Patronus provided *offline/judge-based evaluation* (`LLM-as-a-judge`). It did not provide a runtime deterministic knowledge-graph gate, pre-generation abstention engine, or human-gated audit chain. Note: `FinanceBench` remains an open research benchmark. However, `docs/BENCHMARK_LANDSCAPE.md` notes its 150 open cases are `CC BY-NC-ND 4.0` and require 10-K/10-Q/8-K ingestion.

#### 9. Vectara (HHEM / FCS)
- **Official sources:** [`https://docs.vectara.com`](https://docs.vectara.com), [`https://www.vectara.com/pricing`](https://www.vectara.com/pricing)
- **What Vectara publishes:** Enterprise RAGaaS and agent platform featuring **HHEM** (Hughes Hallucination Evaluation Model). `HHEM-2.1-Open` is on Hugging Face, and `HHEM-2.3` is in the platform. HHEM outputs a calibrated multilingual **Factual Consistency Score (`0.0–1.0`)** via an NLI classifier (`enable_factual_consistency_score: true`) without an LLM judge. Published enterprise pricing starts at **$100,000/yr** (SaaS), **$250,000/yr** (VPC), and **$500,000/yr** (on-premises/air-gapped). It starts after a 30-day trial.
- **Where Vectara wins:** Fast, multilingual NLI-based hallucination scoring, managed hybrid RAG infrastructure, and low-latency retrieval.
- **Where Provenant differs:** Vectara prices from `$100k–$500k/yr` as a full managed RAG platform. It scores factual consistency probabilistically (`0.0–1.0` NLI) over flat chunks. Provenant runs locally at `$0` engine licensing cost. It models **explicit entity relationships and superseded history** in a graph. It abstains *before* generation when paths don't connect and enforces 50 domain-specific regulatory rules. It enforces human sign-off with a SHA-256 audit chain.

---

### C. GraphRAG Frameworks

#### 10. Microsoft GraphRAG
- **Official sources:** [`https://microsoft.github.io/graphrag`](https://microsoft.github.io/graphrag), [`https://github.com/microsoft/graphrag`](https://github.com/microsoft/graphrag)
- **What Microsoft publishes:** Open-source Python library building entity/relationship graphs and hierarchical Leiden community summaries. It has Local, Global, Basic, and **DRIFT** search modes. Community reports link back to underlying entities and text units. The repository has largely shifted to **maintenance mode**. It lacks native temporal versioning (static snapshot with community drift on updates). It incurs high LLM token costs at both index time and DRIFT query time.
- **Where Microsoft GraphRAG wins:** Corpus-wide thematic summarization ("global search" / DRIFT) across large unstructured text dumps.
- **Where Provenant differs:** Provenant indexes news/entities deterministically at `$0` LLM spend (`SpacyExtractor`, though `LLMExtractor` is also supported). It tracks **temporal supersession (`current` vs retired edges)**. It runs `check_answerable` before drafting and checks citations post-draft. It supplies regulatory policy packs, human governance, and SHA-256 audit logging. None of that exists in `microsoft/graphrag`.

#### 11. Neo4j GraphRAG (`neo4j-graphrag`)
- **Official sources:** [`https://neo4j.com/docs/neo4j-graphrag-python`](https://neo4j.com/docs/neo4j-graphrag-python), [`https://github.com/neo4j/neo4j-graphrag-python`](https://github.com/neo4j/neo4j-graphrag-python)
- **What Neo4j publishes:** First-party Python package providing `VectorRetriever`, `VectorCypherRetriever`, `HybridRetriever`, `HybridCypherRetriever`, `Text2CypherRetriever`, and `ToolsRetriever`. It includes Weaviate/Pinecone/Qdrant connectors over Neo4j's mature property graph + vector index. Neo4j itself also documents temporal GraphRAG patterns (e.g., `:SUPERSEDES` edges and Cypher date filtering). These are user-built patterns rather than turnkey governance gates.
- **Where Neo4j GraphRAG wins:** Mature, production-hardened graph database storage and native vector+fulltext+Cypher hybrid indexing. It also has enterprise clustering/RBAC that HydraDB 0.5.0 does not yet match.
- **Where Provenant differs:** `neo4j-graphrag` is a *retrieval SDK*. To match Provenant on Neo4j, a team would still have to build pre-generation non-hub answerability abstention and post-generation citation verification. It would also need 50 regulatory policy rules and sanctions/50%-ownership screening. It would need an AI-proof human disposition inbox, FIBO Entity 360 cards, and the SHA-256 decision audit chain.

---

## 4. Honest Gap Analysis: Where Provenant Trails Today

We observe every limitation below directly in Provenant's code, tests, or `results/` files:

1. **Query latency is far too slow for interactive chat (`25.3 s` median in a 20-question probe; `117.0 s` batch p50).**
   - In `README.md` (line 243), a **20-question retrieval probe** over real dev questions took **25.3 s** median per question cold. The mean was **29.5 s** and p95 `46.4 s`; warm was **2.4 s** (`results/perf/`). In `docs/PREMORTEM.md` (cause 3), single questions measured **17–39 s** on HydraDB 0.5.0 in WSL. One answerability check made ~`12,700` edge reads. Warm runs dropped to `~16–20 s` with per-entity caches. In the 500-question benchmark (`results/metrics.json`), Provenant hit **p50 = 117,043.6 ms (117.0 s)**. Its **p95 = 221,934.3 ms (221.9 s)**. Vector RAG had `0.26 s` p50, reranked RAG `22.3 s`, and Lakera Guard `<50 ms`. `make health`'s `15,000 ms` `prepare_p95_ms` limit is explicitly flagged as **in BREACH today** (`docs/PREMORTEM.md`, line 37). Notably, `results/scale_test.json` shows raw HydraDB 10k-vendor seeks are fast. Name seek p50 was `4.73 ms`, 2-hop p50 `9.81 ms`, and 3-hop p50 `9.93 ms`. The bottleneck is SelfGraph traversal and un-anchored edge scans, not raw DB speed.

2. **Shallow entity and relation extraction depth (`SpacyExtractor`).**
   - The `metrics.json` graph was built at `$0.0` LLM cost using `spacy:en_core_web_sm-3.8.0` (`2,309.7 s` / ~38.5 min for 609 articles). As `src/provenant/extraction.py` shows, `SpacyExtractor` maps a small verb-lemma table (`_VERB_RELATIONS`) via dependency parse. It falls back to symmetric `RELATED_TO` co-mentions (capped at `max_comention_per_sentence=4`, max 120 entities / 150 relations per article). It lacks coreference resolution, nuanced financial/legal relation semantics, and table/PDF/10-K/contract parsers (`docs/BENCHMARK_LANDSCAPE.md`). While `LLMExtractor` exists in `extraction.py`, switching to it removes the `$0` ingest property.

3. **Accuracy tie with reranked RAG and high over-abstention on answerable questions.**
   - On 500 MultiHop-RAG questions (`results/metrics.json`), Provenant (`57.6%`) ties reranked vector RAG (`56.8%`). Worse, Provenant **over-abstained on `177` of `447` answerable questions** (`abstention.precision = 0.2304`, `abstention.f1 = 0.3746`, vs `172` over-abstentions / `0.3813` F1 for reranked RAG). The `citations.strict_support_rate` was `32.22%` (vs `38.55%` for reranked RAG). Similarly, in the 60-question brutal suite (`results/brutal/scorecard.json`), `haiku_provenant` got `29/60` fully correct. That is level with `plain_opus` at `30/60`. `sonnet_provenant` got `31/60` (`13` wrong, `16` partly correct).

4. **Zero named enterprise users, design partners, or security attestations.**
   - Unlike Harvey, Hebbia, LexisNexis, Lakera, or Vectara, Provenant has **no named production customers and no design partners yet**. It also has no SOC 2 Type II / ISO 27001 / ISO 42001 certifications (`docs/PREMORTEM.md`, cause 8; `GTM.md`, section 5). We have not tested the `$299/seat/mo` Team pricing or the design-partner conversion assumptions.

5. **Demo corpus and commercial data-licensing constraints.**
   - Today's graph contains only **609 2023 news articles** and **74,541 OpenSanctions entities** (`CC BY-NC 4.0`, non-commercial only). A paid commercial product cannot ship them without a paid OpenSanctions license. Another option is to switch to OFAC SDN / customer-licensed feeds (`docs/PREMORTEM.md` cause 4, `docs/RISK_ANALYST_USE_CASES.md` section 9). Provenant has **not** run FinanceBench, LegalBench, or any proprietary filing/contract benchmark (`docs/BENCHMARK_LANDSCAPE.md`).

6. **Early-stage storage, audit, and ontology gaps.**
   - **Storage fragility:** HydraDB 0.5.0 / SelfGraph 0.3.0 experienced NUL-byte corruption on hard stops (`PREMORTEM.md` cause 6). It also needed upstream fixes (`hydra-db/selfgraph#1574`, `#1497`).
   - **Audit tail truncation:** `src/provenant/audit.py` (line 95) says the cut is not detectable. Cutting the end off `decision_audit.jsonl` needs an external `head` hash anchor, which is not yet built. Audit records also cover decisions only, not individual graph facts (`docs/ONTOLOGY.md`, line 99).
   - **Ontology & rule limits:** Tenants isolate memory/settings (`vault.py`, `packs.json`), not full ontology RBAC. Action webhooks, Turtle export, and LEI population are unbuilt (`docs/ONTOLOGY.md`, lines 79–106). `POL-012` checks numbers without semantic unit/scale validation (`docs/POLICY_PACKS.md`, line 120).

---

## 5. Positioning Takeaway: How Provenant Wins (and When It Doesn't)

- **Don't compete head-on as a legal/finance data vendor or fast chat wrapper**. Harvey, Hebbia, CoCounsel, and Lexis+ AI own proprietary licensed corpora (Westlaw, Shepard's, FactSet, Capital IQ) and multi-hundred-million-dollar enterprise distribution. Lakera owns `<50 ms` prompt-injection firewalling. Plain vector RAG wins on sub-second speed.
- **Compete as the verifiable, local-first compliance & graph-evidence layer behind the AI teams already use**. Nobody else ships a `$0`-engine-token MCP/CLI harness. It combines: (1) pre-generation graph abstention, (2) deterministic `[n]` citation verification. It also combines (3) 50 regulatory rules with exact framework citations + OFAC 50%/EU 25% ownership math. Finally, it combines (4) temporal fact supersession and (5) an AI-locked human Decision Inbox with a SHA-256 hash chain.
- **Immediate moat-hardening priorities (grounded in `docs/PREMORTEM.md` & `GTM.md`):**
  1. Bring `prepare_p95_ms` below the `15,000 ms` `make health` ceiling (anchored-seek upstream fix, native HydraDB off WSL, precomputed hub neighborhoods).
  2. Replace OpenSanctions demo data with OFAC SDN + customer-owned watchlists/documents. Good examples are 2026 filings or vendor lists where frontier models lack training-data recall.
  3. Ship external daily head-hash anchoring for `decision_audit.jsonl` and secure the first 2–5 measured risk/compliance design partners.

---

## 6. Cited Vendor & Repo Sources

**External Vendor & Project Pages (checked 15 December 2026):**
- **Harvey AI:** https://harvey.ai/platform | https://harvey.ai/security
- **Hebbia:** https://www.hebbia.com | https://www.hebbia.com/product | https://www.hebbia.com/security
- **Thomson Reuters CoCounsel:** https://legal.thomsonreuters.com/en/products/cocounsel
- **LexisNexis (Lexis+ AI / Protégé):** https://www.lexisnexis.com/en-us/products/lexis-plus-ai | https://www.lexisnexis.com
- **Guardrails AI:** https://www.guardrailsai.com/docs | https://hub.guardrailsai.com
- **NVIDIA NeMo Guardrails:** https://docs.nvidia.com/nemo/guardrails | https://github.com/NVIDIA-NeMo/Guardrails
- **Lakera (Check Point):** https://www.lakera.ai/lakera-guard | https://platform.lakera.ai
- **Patronus AI:** https://www.patronus.ai | https://docs.patronus.ai
- **Vectara:** https://docs.vectara.com | https://www.vectara.com/pricing
- **Microsoft GraphRAG:** https://microsoft.github.io/graphrag | https://github.com/microsoft/graphrag
- **Neo4j GraphRAG:** https://neo4j.com/docs/neo4j-graphrag-python | https://github.com/neo4j/neo4j-graphrag-python

**Provenant Local Evidence:**
- `src/provenant/mcp_server.py`, `src/provenant/mcp_ontology.py`, `src/provenant/harness.py`, `src/provenant/governance.py`, `src/provenant/packs/*.py`, `src/provenant/screening.py`, `src/provenant/retriever.py`, `src/provenant/extraction.py`, `src/provenant/audit.py`, `src/provenant/ontology/`
- `results/metrics.json`, `results/report.md`, `results/scale_test.json`, `results/brutal/scorecard.json`, `results/brutal/scorecard.md`, `results/personas/scorecard.json`, `results/personas/scorecard.md`, `results/brutal_redteam_report.md`
- `docs/BENCHMARK_LANDSCAPE.md`, `docs/PREMORTEM.md`, `docs/RISK_ANALYST_USE_CASES.md`, `docs/POLICY_PACKS.md`, `docs/ONTOLOGY.md`, `docs/CALIBRATION_2026-12-14.md`, `README.md`, `GTM.md`
