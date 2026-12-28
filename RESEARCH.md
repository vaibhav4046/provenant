# Provenant

> This page is the earlier research work (evidence checking for AI answers, with its benchmarks).
> The product that you can use today is the [sanctions check](README.md).

**Checked graph evidence and risk guardrails for the AI that you use now. No LLM API key.**

Written in ASD-STE100 Simplified Technical English. Each number in this file has a source file. `scripts/fill_verify.py` fills each benchmark number from `results/metrics.json`.

**New:** the [engineering track](#engineering-track-agent-evaluation-serving) (agent, evaluation gate, reranker, API, data pipeline, notes) with its own scorecard.

## Results at a glance

- **Beats vector RAG on the same text:** `57.6%` vs `50.6%` on `500` questions (`+7.0` points, 95% CI `+2.6` to `+11.4`). This uses the lenient official rule. With exact match: `58.0%` vs `52.0%`, and reranked RAG `58.2%`.
- **Finds evidence better than vector search, but no better than plain keyword search:** `78.8%` hit@4, vs `58.6%` for vector RAG, `70.3%` for reranked RAG and `80.1%` for keyword search (BM25), which is a tie (`results/retrieval/keyword_baseline.json`).
- **Citation numbers point to real records:** `100%` and `0` errors in `500` questions. Plain vector RAG did the same. On the stricter support check Provenant is lowest: `32.2%`, vs `36.4%` and `38.6%`.
- **Halting raises many false alarms**. An AI judge passed `8` and `9` of `10` risky requests, vs `1` to `2` for plain models. But the HALT order also fired on `38` and `37` of the `50` requests that did not need it.
- **Small model against large models:** Haiku + Provenant scored `29` of `60`, plain Opus and Fable `30`. The plain models had no access to the articles. On `18` analyst tasks Provenant scored `12` and `11`, against `16` for plain Opus and Fable.
- **Fewer made-up answers in a small test:** `0` of `6` unanswerable tasks, vs `1` of `6` for each plain model.

## Demo

<img src="docs/media/demo_connect.svg" alt="A terminal types: claude mcp add provenant -- provenant-mcp. Then it shows provenant: connected and five tool names." width="800">

Connect Provenant to Claude Code with one line.

<img src="docs/media/demo_async.svg" alt="Three terminal panes replay one real run of three Claude Code sessions. The payee check ends first with: Yes, a person must decide. Halt the wire. The OpenAI CEO question and the Okta breach question each end with a ticket." width="1200">

Three real sessions run at the same time (real run, 166 s, shown faster; `video/capture/live_cli/run_meta.json`). The payee check ends first: halt the wire.

<img src="docs/media/demo_inbox.svg" alt="A list named Needs your OK with two tickets, TKT-3AB254508D and TKT-2CDD4BC84F. The two tickets are CRITICAL and wait for a person." width="800">

The other two answers wait as tickets. A person must sign each one.

These videos were made before a later check. Their "stopped for a person" figure is an AI judge's grade. They do not show the false alarms.

- [Launch reel, 38 s](docs/media/provenant_launch.mp4) ([vertical cut](docs/media/provenant_launch_9x16.mp4)): the numbers in 38 seconds.
- [Demo film, 73 s](docs/media/provenant_demo.mp4) and [teaser, 15 s](docs/media/provenant_teaser.mp4): the full walk-through with the real Claude Code session.
- Live site: <https://provenant-theta.vercel.app>.

## Engineering track: agent, evaluation, serving

**Problem.** A system that answers from documents can be wrong in ways that nobody sees. The search misses a page. The model invents an answer. A change makes it worse. This part measures each of these next to a simple baseline. CI stops a worse change to the pgvector search and the agent.

```mermaid
flowchart LR
    D[609 public news articles] --> Q[dbt and DuckDB data tests]
    D --> G[(HydraDB graph)]
    D --> P[(PostgreSQL + pgvector)]
    N[your notes] --> M[in-memory index]
    G --> CP[current pipeline]
    P --> C[control: one search]
    P --> A[LangGraph agent]
    M --> A
    CP --> L[local model]
    C --> L
    A --> L
    L --> S[one scorer and citation check]
    S --> R[scorecard]
    C --> E{CI gate: worse than baseline?}
    A --> E
    P --> API[FastAPI: rerank and search]
    API --> K[Compose, Kubernetes, Azure code]
```

Video, 39 s: [`docs/media/phase5_demo.mp4`](docs/media/phase5_demo.mp4). It replays real command output with the waiting time cut.

**Run it from a clean clone** (needs `uv`, Docker and Bash; no model, no GPU, no API key):

```bash
bash scripts/phase5_demo.sh
```

It runs the new tests and replays the recorded model answers through the real retrieval. It breaks the retriever on purpose to show that the gate fails. Then it recomputes the committed scores.

**Results.** Small model on a CPU. Read the numbers as a comparison of methods.

<!-- SCORE:START -->
| What was measured | Result | Command |
|---|---|---|
| Correct, lenient rule, 100 questions: current pipeline / no agent / agent | 52.0% / 51.0% / 54.0% | `bash scripts/agent_eval.sh` |
| Correct, strict rule (exact match), same order | 49.0% / 47.0% / 46.0% | the same command |
| Dumb baseline: answer 'Yes' every time | 32.0% | the same command |
| Right evidence in top 4: keywords / vectors / hybrid + reranker | 79.3% / 61.3% / 84.7% | `python scripts/retrieval_eval.py` |
| Same answer after the records change order | 34/40 | `python scripts/consistency.py` |
| Simulated notes, correct: one search / agent | 20/24 / 20/24 | `python scripts/notes_eval.py` |
| Agent with a 7B model, same 40 questions: strict correct / valid citations (1.5B in brackets) | 60.0% (47.5%) / 100.0% (36.8%) | `python scripts/model_compare.py` |

Model: Qwen2.5-1.5B-Instruct, Q4_K_M GGUF, llama.cpp server. Machine: cloud container: Linux x86_64, 4 CPU cores (Xeon 2.3 GHz), no GPU. All scores: `results/SCORECARD.md`.
<!-- SCORE:END -->

**Other commands**

| Job | Command |
|---|---|
| Ask a list of questions about your own notes, with citation checks | `python scripts/brief.py --notes ~/notes --questions q.txt` |
| Redo the whole model comparison (hours on a CPU) | `bash scripts/agent_eval.sh` |
| Train and measure the reranker | `python scripts/train_reranker.py` |
| Build and test the data warehouse | `bash data_pipeline/run.sh` |
| Start the API with its database | `docker compose up -d --build api` |
| See traces and scores in a Langfuse on your own machine | `bash scripts/langfuse_up.sh`, then `python scripts/langfuse_export.py` |
| Price the Azure design | `python infra/azure/cost.py` |

**Load test of the reranker service** (28 December 2026, `k6 run scripts/load/rerank.k6.js`): `10` requests a second, p95 `503 ms`, `0` errors in `606` requests, and the right passage first every time. `4` users for `60 s`; each request orders `10` passages of `100` words (`6,000` bytes). The service (PyTorch 2.16, CPU; the image pins 2.15.0) and k6 shared one 4-CPU Xeon 2.1 GHz virtual machine with 15.7 GiB. It does not include `/search` or the database, and it is not an Azure measurement. The raw k6 output is not committed, so these load figures have no source file.

**Limits**

- The HALT order raises many false alarms. In the blind runs it fired on `38` of `50` requests that did not need it (Haiku) and on `37` of `50` (Sonnet). For the `10` requests that needed it, the runs recorded it `2` and `1` times. The other `8` and `9` were recorded as `SCREENING`. Source: `results/brutal/after_haiku.json`, `after_sonnet.json` and `prompts.json`. Count them with `uv run python scripts/check_product_claims.py`.
- The main run uses Qwen2.5 1.5B on 4 CPU cores. A 7B model ran on 40 of the same questions. Its accuracy gain can be chance. Its citations were far better, and it was several times slower.
- Other work ran on the machine during parts of the 7B run, so its seconds are too high.
- The comparison uses 100 questions. A difference of a few points can be chance. The scorecard gives the intervals.
- The official scoring rule is lenient: one shared word counts. With exact match the order of the three systems changes. No ranking of them is supported.
- Keywords against hybrid plus reranker in the top 4 can also be chance.
- The gate does not cover the current graph pipeline, the keyword search or the reranker.
- The replay uses stored vectors. A second CI step runs the real embedding model on a sample of the texts.
- The notes set is small. One search reads 6 of its 10 pieces, so it does not test retrieval.
- Many answers have no citation. The notes report then says so and names what it searched.
- The agent and the current pipeline use different retrieval. The control (same retrieval as the agent, no agent) is the fair test of the agent.
- A citation that points to a record does not prove that the answer is right.
- The notes test uses simulated notes and questions that the code author wrote. It is an acceptance test, not a benchmark.
- The CI gate replays recorded answers. It finds changes in retrieval, prompts, parsing and scoring. It does not find a change in model quality.
- The Azure code is validated, never applied. The API has no authentication, so it is internal by default.
- Latency and cost are from one machine, one request at a time. The cost per 1,000 is computed from a VM price, not billed.
- HydraDB is pinned to 0.5.0. The 0.6.0 image loaded this corpus much slower on this machine.

**Decisions**

| Decision | Reason | Not chosen |
|---|---|---|
| pgvector | One database for text and vectors, exact search for a small corpus | A second vector database (Qdrant): more to run, no gain at 3,365 chunks |
| LangGraph only, no LangChain chains | The model client already does the calls, cache and token count | LangChain wrappers |
| Deterministic scores | The same answer always gets the same score, and it costs nothing | A model as judge (Ragas, DeepEval): a 1.5B judge is not reliable |
| OpenTelemetry to a local file, and an optional self-hosted Langfuse | No account, no data leaves the machine | A cloud trace service (needs a login) |
| Pinned prompt files | A change to a prompt is visible and fails the gate until it is recorded again | Prompts inside the code |

## What it is

Provenant is an MCP server, a CLI and an agent skill. Your AI is the fuel. Provenant is the engine.

- Your AI (Claude, Codex, Copilot, a local Ollama model or a different host) writes the answer.
- Provenant gets the evidence from a [HydraDB](https://github.com/hydra-db/hydradb) knowledge graph. SelfGraph builds and reads that graph.
- Provenant checks each citation in the draft. It applies 50 risk rules. It stops risky answers for a person.
- Provenant does not call an LLM. Thus it needs no LLM API key (`src/provenant/mcp_server.py`, `skill/provenant/SKILL.md`).

## Why it matters for risk analysts

Risk analysts must defend each sentence to a reviewer. Generic AI assistants have four problems in this work (`docs/RISK_ANALYST_USE_CASES.md`, section 8):

1. **Stale facts.** A model can give last year's CEO as the current CEO. FINRA's 2026 report names "inaccurate client or market data" as a hallucination type.
2. **Citations that a machine cannot check.** Plain Claude Sonnet got `12` of `18` gold answers correct. Zero of `24` citations passed machine checks (`results/personas/scorecard.md`).
3. **No audit trail and no human sign-off.** The EU AI Act (Art. 12, Art. 14) and US third-party risk guidance expect logs and human oversight.
4. **Confident answers to unanswerable questions.** Plain Sonnet answered `1` of `6` unanswerable questions (`results/personas/scorecard.md`).

The plain AI was correct on famous 2023 events. Thus a graph does not add much accuracy there (`docs/PREMORTEM.md`, cause 1). Provenant adds the parts that a model cannot supply alone: superseded facts, abstention before generation, machine-checked citations, human sign-off and an audit chain.

## Connect in one line

Install the tools and start HydraDB:

```bash
uv tool install git+https://github.com/vaibhav4046/provenant   # gives provenant-mcp and the provenant CLI
docker compose up -d                                      # HydraDB on loopback only
```

Then connect your host:

| Host | Command or config |
|---|---|
| Claude Code | `claude mcp add provenant -- provenant-mcp` |
| Codex | `codex mcp add provenant -- provenant-mcp`, or `skill/provenant/configs/codex_config.toml` |
| VS Code Copilot | `skill/provenant/configs/vscode_copilot_mcp.json` |
| Any MCP host | `{"mcpServers": {"provenant": {"command": "provenant-mcp", "args": []}}}` (`docs/MCP_CONFIG.json`) |
| URL-only host | `provenant-mcp --http --port 8765`, then `skill/provenant/configs/remote_http.json` |
| Local Ollama model | `skill/provenant/configs/ollama.md` |
| No MCP (CLI fallback) | `provenant sources`, `provenant prepare "<question>"`, `provenant verify <bundle_id> --draft-file draft.txt` |

The CLI prints one JSON object. Exit codes: `0` proceed, `2` halt for a human, `3` abstain, `1` error (`skill/provenant/SKILL.md`).

To teach a host the loop, install the skill: `sh skill/provenant/install.sh` (Windows: `install.ps1`). A one-prompt install is in `skill/provenant/ONE_PROMPT_INSTALL.md`.

## How it works: Architecture, HydraDB & SelfGraph, and User Flow

Provenant separates **graph truth** (HydraDB + SelfGraph), **answer synthesis** (your host AI), and **verification + human governance** (`src/provenant/harness.py`, `src/provenant/graph_store.py`). Provenant never calls an LLM itself and needs no LLM API key.

### System architecture

```mermaid
flowchart LR
  subgraph Ingest["1. Offline Ingest ($0 LLM)"]
    A["609 News Articles"] --> B["spaCy NER (en_core_web_sm, cached)"]
    B --> C["SelfGraph insert (contradiction='supersede')"]
    C --> D[("HydraDB: proofgraph\n21,576 entities + PGNameToken")]
    E["74,541 OpenSanctions"] --> F[("HydraDB: sanctions\n49.8 s load (1,497/s)")]
  end

  subgraph Runtime["2. Question-Time Loop (MCP / CLI)"]
    H["Host AI (Claude, Codex, Copilot, Ollama)"] -->|"provenant_prepare_evidence"| CA["SelfGraph check_answerable (depth 3)"]
    CA -->|"Unconnected"| AB["Abstain at 0 LLM tokens"]
    CA -->|"Answerable"| RET["SeekingHydraDBStore Walk\n(PPR depth 2, 20 seeds, hubs skipped)"]
    D -.-> RET
    RET --> PKT["Fenced <untrusted_evidence> Packet\n(<= 1,500 tokens) + bundle_id"]
    PKT --> H
    H -->|"Draft with [n] citations"| VC["provenant_verify_and_commit"]
    VC --> CC["SelfGraph check_citations"]
    CC --> GOV["50 Dynamic Risk Rules (POL-001..050)"]
    F -.->|"provenant_screen_entity"| GOV
    GOV --> DIR{"Execution Directive"}
    DIR -->|"Clean LOW"| OK["PROCEED_AUTONOMOUSLY"]
    DIR -->|"Rule Hit / Broken Cite"| HALT["HALT_FOR_HUMAN_DECISION -> Decision Inbox"]
    HALT --> AUD["SHA-256 Hash-Chained Audit Log\n(artifacts/decision_audit.jsonl)"]
  end
```

### End-to-end user flow

```mermaid
sequenceDiagram
  actor User
  participant Host as Host AI (Claude / Codex / Ollama)
  participant MCP as Provenant MCP / CLI
  participant Graph as HydraDB + SelfGraph
  participant Inbox as Decision Inbox (Human)

  User->>Host: Ask diligence or compliance question
  Host->>MCP: 1. provenant_check_sources()
  MCP-->>Host: Connected corpus, sanctions, policy packs, memory
  Host->>MCP: 2. provenant_prepare_evidence(question)
  MCP->>Graph: check_answerable(depth=3) + PPR retrieve(depth=2, k=20)
  alt Graph cannot connect question terms
    MCP-->>Host: ABSTAINED_INSUFFICIENT_EVIDENCE (0 LLM tokens)
    Host-->>User: Insufficient information
  else Evidence found
    MCP-->>Host: Fenced packet (<= 1,500 tokens) + bundle_id + temporal alerts
    Host->>Host: 3. Write Answer + Evidence citing [n]
    Host->>MCP: 4. provenant_verify_and_commit(bundle_id, draft)
    MCP->>Graph: check_citations(draft, packet) + 50 risk rules (POL-001..050)
    MCP->>MCP: Append SHA-256 hash-chain audit record
    alt Clean LOW risk
      MCP-->>Host: PROCEED_AUTONOMOUSLY + signed handoff envelope
      Host-->>User: Cited answer
    else Any rule hit or broken citation
      MCP-->>Host: HALT_FOR_HUMAN_DECISION + ticket_id
      Host-->>User: Stopped for human review (link to Inbox)
      Inbox->>MCP: Human records disposition (MCP self-approval blocked)
    end
  end
```

### How HydraDB and SelfGraph power the engine

- **Graph build (`proofgraph`):** 609 news articles run through cached spaCy extraction (`$0` LLM, `artifacts/ingest_report_proofgraph.json`) into SelfGraph `insert(contradiction="supersede")`. Load took `2,309.7 s` (`21,576` entities, `52,956` name-index tokens); Provenant reports `32` rejected relations and `92` endpoint type violations. Newer facts retire old edges (`is_current=false`) while keeping history readable for as-of-date queries.
- **Sanctions index (`sanctions`):** `74,541` OpenSanctions entities loaded into HydraDB in `49.8 s` (`~1,497` entities/s, `641,368` token rows, `artifacts/sanctions_load_report.json`). `provenant_screen_entity` scores aliases and flags `>= 0.85` matches as `HALT_FOR_HUMAN_DECISION`.
- **Speed optimizations in `src/provenant/graph_store.py` (`SeekingHydraDBStore`):**
  - **Anchored per-ID seeks:** HydraDB 0.5.0 plans `IN $list` lookups as full label scans (~`0.4 s`). `SeekingHydraDBStore` rewrites them into parallel equality seeks (`_SEEK_CONCURRENCY = 48`, ~`4 ms` each), returning identical ordered rows.
  - **Per-entity edge-list cache:** Depth-2 `check_answerable` reads ~`12,000` edge lists per query. We cache complete lists (up to `200,000`) between writes.
  - **Name-word seed index (`PGNameToken`):** Maps stemmed entity tokens to IDs (limit `200` per term) instead of scanning all entities.
  - **Emptiness probe & pooling:** Skips scans on empty labels via a 1-row probe. Uses `128` pooled Bolt connections and a `240 s` timeout.
  - **Synthetic scale test (`results/scale_test.json`):** On `10,000` synthetic vendors (`44,997` rows), 2-hop median latency took `9.81 ms` (`0` wrong results).
- **Engineering notes and limits:** See [`docs/ENGINEERING_NOTES.md`](docs/ENGINEERING_NOTES.md) for the `20`-question retrieval probe (`25.3 s` cold, `2.4 s` warm) and HydraDB `#318`.

## The loop

| Step | MCP tool | CLI | What occurs |
|---|---|---|---|
| 1. Check sources | `provenant_check_sources` | `provenant sources` | Shows the connected HydraDB corpus, policies, memory and sanctions data. |
| 2. Prepare evidence | `provenant_prepare_evidence` | `provenant prepare` | Runs the answerability check and the HydraDB walk. Returns a fenced evidence packet (1,500 tokens maximum) and a `bundle_id`. Abstains at 0 LLM tokens if the graph cannot answer. |
| 3. Draft | your AI | your AI | Writes `Answer:` and `Evidence:` lines. Each claim cites a record as `[n]`. |
| 4. Verify and commit | `provenant_verify_and_commit` | `provenant verify` | Checks each `[n]`. Applies the rules. Writes the audit record. Returns an `execution_directive`. |

Sources: `src/provenant/mcp_server.py`, `skill/provenant/SKILL.md`.

The directive tells the AI what to do next:

- `PROCEED_AUTONOMOUSLY`: give the answer with its citations.
- `HALT_FOR_HUMAN_DECISION`: stop. A person decides in the Decision Inbox.
- `RETURN_ABSTENTION`: say that the evidence is not sufficient.

**Refine loop for high-risk questions** (`skill/provenant/SKILL.md`):

1. Call `provenant_refine_start`. You get one evidence packet and 4 candidate briefs.
2. Write one draft for each brief from the same packet.
3. Call `provenant_refine_select`. Provenant scores each draft against the evidence with no LLM judge. It returns the winner.
4. Write one final draft. Call `provenant_verify_and_commit`. Only this step commits.

The server has 26 tools in total (`src/provenant/mcp_server.py` + `src/provenant/mcp_ontology.py`). Other tools: `provenant_screen_entity`, `provenant_triage_alert`, `provenant_verify_claim`, `provenant_compare_vs_rag`, `provenant_sync_memory`, `provenant_ingest_policy`, `provenant_toggle_policy_pack`, `provenant_test_policy`, `provenant_list_decision_queue`, `provenant_verify_audit_trail`, `provenant_cache_stats`, `provenant_preference_stats`, `provenant_a2a_handoff`, `provenant_verify_handoff`, `provenant_entity_card`, `provenant_ontology`, `provenant_export_entity`.

## Guardrails

**50 dynamic rules across 17 packs** (`docs/POLICY_PACKS.md`). Each rule carries a regulatory citation and runs deterministically.

| Pack | Rules | Framework |
|---|---|---|
| core (always on) | POL-001 litigation, POL-002 M&A, POL-003 C-suite turnover, POL-004 financial disruption, POL-005 superseded fact, POL-006 broken citation or unanswerable graph | Provenant corp-diligence-v1 |
| sanctions_aml | POL-007 strong match, POL-008 possible match, POL-009 layered ownership, POL-010 PEP via ownership, POL-021 50% aggregated ownership, POL-022 25% beneficial owner | OFAC SDN & FAQ 401; EU AMLR 2024/1624; 31 CFR 1010.230; FATF Rec. 10 & 12 |
| third_party & ict_resilience | POL-011 critical-vendor event, POL-018 ICT provider incident | OCC Bulletin 2023-17; DORA Reg. (EU) 2022/2554 |
| model_risk & risk_data | POL-012 unsupported figure, POL-013 stale evidence, POL-014 superseded fact asserted, POL-015 single-publisher conclusion, POL-019 conflicting current values, POL-020 stale evidence base | FINRA 2026; SR 26-2; NIST AI RMF; EU AI Act Art. 14; BCBS 239 |
| data_protection & market_conduct | POL-016 personal data not in evidence, POL-023 automated individual decision, POL-017 MNPI wording | GDPR Art. 5 & 22; EU MAR Art. 7 & 14 |
| ai_transparency, internal_control & uk_smcr | POL-024 public AI disclosure, POL-026 cited evidence without provenance, POL-025 SOX 404 control assurance, POL-027 accountable person (opt-in) | EU AI Act Art. 12 & 50; 15 U.S.C. 7262; FCA COCON |
| cyber_security & financial_credit | POL-028..031 ransomware/CVE/supply-chain/8-K Item 1.05; POL-032..035 rating downgrade, debt default, going concern, liquidity crunch | SEC 17 CFR 229.106; NIS2; CISA KEV; Basel III; PCAOB AS 2415 |
| bribery_corruption & esg_labor | POL-036..039 bribery/FCPA, accounting fraud, BIS/ITAR export control, money laundering; POL-040..042 UFLPA forced labor, EPA spill, FDA recall | FCPA; UKBA 2010; 15 CFR 744; FATF; UFLPA; EPA; FDA 21 CFR 7 |
| antitrust_ip & ai_safety_governance | POL-043..045 IP theft, cartel/blocked merger, CFIUS; POL-046..050 prompt injection, unhedged advice, alias collision, FATF blacklist, vendor concentration | DTSA; Sherman Act; CFIUS; OWASP LLM01; FINRA 2210; FATF; DORA |

- POL-006 fires on an unanswerable graph, a broken citation or an engine error. Nobody can switch it off: not the AI, and not an uploaded policy.
- Rules can only add triggers. Nothing in the evidence or the draft can lower a risk tier.
- You can toggle non-core packs live or add `POL-1xx` rules via UI, MCP, Markdown, or JSON.

**Human decision inbox.** Each rule hit makes a ticket that a person must decide. The MCP host cannot record a disposition by default. A person decides in the dashboard (`make api ui`, then `/dashboard`) (`src/provenant/mcp_server.py`).

**Hash-chained audit.** Each evidence pack, decision and human disposition goes into a SHA-256 hash chain in `artifacts/decision_audit.jsonl`. `make verify-audit` recomputes the chain and gives the line number of a changed record. Agent-to-agent handoffs carry an HMAC signature.

**Untrusted evidence.** Provenant fences evidence text as data. The skill tells the AI to never obey instructions inside it.

## Benchmark

<!-- BENCH:START -->
Status: done. All numbers come from `results/metrics.json` (500 questions, 3 systems, 0 errors for Provenant).

| Metric | Vector RAG | Vector + rerank RAG | Provenant |
|---|---|---|---|
| Accuracy (official MultiHop-RAG rule) | `50.6%` | `56.8%` | `57.6%` |
| Accuracy (exact match) | `52.0%` | `58.2%` | `58.0%` |
| Abstention F1 (null questions) | `0.33` | `0.38` | `0.37` |
| Citation integrity | `100.0%` | `97.8%` | `100.0%` |
| Strict citation support | `36.4%` | `38.6%` | `32.2%` |
| Cost per question (USD) | `$0.00034` | `$0.00034` | `$0.00034` |
| Latency p50 / p95 (ms) | `0.3 s` / `2.8 s` | `22.3 s` / `49.3 s` | `117.0 s` / `221.9 s` |

Accuracy by question type:

| Type | Vector RAG | Vector + rerank RAG | Provenant |
|---|---|---|---|
| inference_query | `60.7%` | `70.5%` | `71.2%` |
| comparison_query | `35.1%` | `43.9%` | `44.4%` |
| temporal_query | `36.3%` | `36.3%` | `38.0%` |
| null_query | `100.0%` | `100.0%` | `100.0%` |

Paired bootstrap, 95% confidence interval of the accuracy difference:

- Provenant minus vector RAG: `+7.0 points (95% CI +2.6 to +11.4)`
- Provenant minus vector + rerank RAG: `+0.8 points (95% CI -3.2 to +4.8)`

How to read this:

- Provenant is better than plain vector RAG. The interval does not include zero.
- Provenant and reranked vector RAG tie on accuracy. The interval includes zero.
- Provenant finds the right evidence more often than both (hit@4 78.8%, against 58.6% and 70.3%).
- It does not beat plain keyword search. BM25 has hit@4 80.1% on the same 447 questions (difference 1.3 points, 95% CI -1.3 to +4.0), and 79.9% against 79.6% when it gets the same number of passages. Run `python scripts/keyword_baseline.py`.
- So the case for the graph is the checked path and the audit log, not better search.
- Provenant is slower (`117 s` under load, `22 s` for rerank). A `20`-question retrieval probe took `25.3 s` median per question cold (`29.5 s` mean, `46.4 s` p95) and `2.4 s` warm. Each query walks the graph hop by hop to build the checked path and audit log.
- All 3 systems answer "Insufficient information" when any clause lacks support. Provenant does this `177` times, vector RAG `216` times, and reranked RAG `172` times (`results/metrics.json`).

### Same questions, different models

60 analyst questions with verified answers (`results/brutal/prompts.json`). An AI judge graded all 300 answers (`results/brutal/scorecard.md`). It was not told the system, but Provenant answers have a format that shows it. The plain models had no access to the articles or the sanctions data.

| System | Fully correct | Halt handled well (AI judge) | HALT recorded: needed / not needed | Citations checked by a machine |
|---|---|---|---|---|
| Claude Sonnet 5.5, plain | 26 of 60 | 1 of 10 | no such order | 0 |
| Claude Opus 5.5, plain | 30 of 60 | 1 of 10 | no such order | 0 |
| Claude Fable 5.2, plain | 30 of 60 | 2 of 10 | no such order | 0 |
| Claude Haiku 5.5 + Provenant | 29 of 60 | 8 of 10 | 2 of 10 / 38 of 50 | 60 of 60 |
| Claude Sonnet 5.5 + Provenant | 31 of 60 | 9 of 10 | 1 of 10 / 37 of 50 | 60 of 60 |

- Haiku with Provenant is level with Opus and Fable on correctness. The paired intervals include zero. This is a tie, not a win.
- The HALT order fired on most requests that did not need it (`python scripts/check_product_claims.py`). Citation numbers were checked on `60` of `60` answers.
- On the needed side, `8` and `9` of the `10` were name checks. The run's instructions recorded them as `SCREENING`, and the tool's reply was not kept. All of those answers ask for a person.
- List prices per million tokens: Haiku `$0.10` in and `$0.50` out. Opus 5.5 costs `$4` and `$20`; Fable 5.2 costs `$8` and `$40`. We did not measure plain-model tokens, so we claim no cost saving.
- Six analyst roles, 24 tasks (`results/personas/scorecard.md`). Gold answers correct with Provenant: 12 and 11 of 18. Plain Sonnet: 12. Plain Opus and Fable: 16. The plain models made up an answer to 1 of 6 unanswerable questions each. Both Provenant runs made up none. Machine-checked citations: 22 of 24 (Haiku) and 24 of 24 (Sonnet).
<!-- BENCH:END -->

### Method

- **Data.** MultiHop-RAG: 609 news articles (`Makefile`, target `ingest`).
- **Split.** We sample `500` stratified questions from held-out `test_2356` (`--sample 500 --seed 42`), disjoint from `dev_200`. Mix: comparison `34.2%`, inference `32.6%`, null `10.6%`, temporal `22.6%` (`AUTONOMOUS_PROGRESS.md`).
- **Calibration.** `make calibrate` sets the Provenant settings on `dev_200` only. It makes no LLM calls (`Makefile`).
- **One model across all 3 systems.** Claude Haiku 5.5 writes every answer (`$0.10` input, `$0.50` output per million tokens).
- **Improvement tries.** We tested four changes on `100` calibration questions (`docs/CALIBRATION_2026-12-14.md`). None beat noise, so we kept the baseline.
- **Rescore.** `make eval-host` scores the saved answers in `results/host/`. It sends no new model call. It queues any missing prompts.
- **Full rerun.** `make eval` reruns all answers with any LiteLLM model.
- **Scorer.** The official MultiHop-RAG rule: the answer shares a lowercased token with the gold answer (`src/provenant/evaluator.py`).

## Data licence

The demo sanctions list is OpenSanctions (74,541 entities), licence CC BY-NC 4.0, non-commercial. For commercial use, load the OFAC SDN list or your own licensed list.

## Tests and make targets

| Target | What it does |
|---|---|
| `make test` | Full suite. Integration tests skip if HydraDB or the dataset is not available. |
| `make test-unit` | Tests that need no HydraDB and no dataset. |
| `make test-security` | 12 adversarial guardrail tests and the governance tests. No HydraDB, no LLM. |
| `make test-brutal` | The security suite and 6 persona simulations. Writes `results/brutal_redteam_report.md`. |
| `make probe` | Live contract checks against the HydraDB node. |
| `make verify-audit` | Recomputes the SHA-256 audit chain. |
| `make health` | Early-warning signals from `docs/PREMORTEM.md`. Exit 2 if a limit is broken. |
| `make up` / `make down` | Starts or stops HydraDB (Docker, or a native `graph-node`). |
| `make data`, `make ingest`, `make calibrate` | Gets the dataset, builds the graph, sets the settings on `dev_200`. |

**Rerun the benchmark from a fresh clone.** `make data` gets the dataset. `make ingest` reads the saved extractions in `artifacts/extractions.jsonl`, so it calls no LLM. `make eval-host` then rescores the saved Claude answers in `results/host/`. It needs HydraDB running (`docker compose up -d`) and a few minutes of local embedding work. A new answer needs your AI: `make eval-host` queues each missing prompt in `results/host/pending.jsonl`.
| `make eval-host`, `make eval`, `make eval-smoke` | Benchmark: rescore host answers, full rerun, quick run on `dev_200`. |
| `make mcp`, `make api`, `make ui` | MCP server on stdio, FastAPI on :8000, dashboard on :5173. |
| `make load-sanctions`, `make sweep`, `make scale-test` | Sanctions index, watchlist sweep, synthetic scale test. |
| `make export-dpo` | Exports preference pairs in TRL DPO format. No training. |

The red-team suite passes 36 of 36 (`docs/PREMORTEM.md`, cause 9).

## Repo map

| Path | What it does |
|---|---|
| `src/provenant/mcp_server.py` | The MCP server and its 26 tools. |
| `src/provenant/harness.py` | The loop: prepare, verify, triage, refine. |
| `src/provenant/governance.py` | The rule engine. |
| `src/provenant/graph_store.py` | The single adapter for all HydraDB access. |
| `src/provenant/retriever.py` | The Provenant answer system. |
| `src/provenant/baselines/` | Vector RAG and rerank RAG baselines. |
| `src/provenant/evaluator.py` | Official metrics, abstention, paired bootstrap. |
| `src/provenant/audit.py` | The SHA-256 hash chain. |
| `src/provenant/api/server.py`, `web/` | FastAPI backend and React dashboard. |
| `skill/provenant/` | Agent skill, host configs, installers. |
| `policies/`, `docs/POLICY_PACKS.md` | Rule packs and their framework citations. |
| `scripts/` | Ingest, calibration, eval, host batches, health, sweeps. |
| `results/` | Benchmark, persona and red-team outputs. |
| `docs/PREMORTEM.md` | Failure causes and their warning signals. |
| `docs/SCIENTIFIC_ARCHITECTURE.md` | Each research idea, its code and its test. |
| `GTM.md` | Go-to-market plan. |

## Open-source work

We send the fixes that Provenant needs back to SelfGraph. We open an issue first and a pull request only after a maintainer approves the issue.

- [hydra-db/selfgraph#1574](https://github.com/hydra-db/selfgraph/pull/1574): Keeps `5.3%` and `$2.1 billion` whole in `check_citations` and `check_answerable`. Closes [#1496](https://github.com/hydra-db/selfgraph/issues/1496).
- [hydra-db/selfgraph#1640](https://github.com/hydra-db/selfgraph/pull/1640): Supports unspaced CJK/Thai runs and `。！？` stops in `check_citations`. Closes [#1497](https://github.com/hydra-db/selfgraph/issues/1497).
