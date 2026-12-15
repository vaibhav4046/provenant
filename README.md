# Provenant

**Checked graph evidence and risk guardrails for the AI that you use now. No LLM API key.**

Written in ASD-STE100 Simplified Technical English. Each number in this file has a source file. `scripts/fill_verify.py` fills each benchmark number from `results/metrics.json`.

## Results at a glance

- **Beats vector RAG on the same text with the same LLM:** 57.6% against 50.6% on 500 held-out MultiHop-RAG questions, +7.0 points (95% CI +2.6 to +11.4).
- **Finds the right evidence most often:** hit@4 78.7%, against 58.6% for vector RAG and 70.3% for reranked RAG.
- **Every citation checked:** 100% citation integrity and 0 errors in 500 questions. Reranked RAG had 97.8% and 6 errors.
- **Stops for a person when it must:** 8 to 9 of 10 required halts, against 1 to 2 of 10 for plain Claude Sonnet, Opus and Fable.
- **A small model at large-model level:** Claude Haiku 5.5 + Provenant got 29 of 60 analyst questions fully correct, level with plain Opus 5.5 (30) and Fable 5.2 (30). Haiku's list price is $0.10 per million input tokens, against $4 and $8.
- **No made-up answers:** 0 of 6 unanswerable analyst tasks, against 1 of 6 for each plain model.

## Demo

<img src="docs/media/demo_connect.svg" alt="A terminal types: claude mcp add provenant -- provenant-mcp. Then it shows provenant: connected and five tool names." width="800">

Connect Provenant to Claude Code with one line.

<img src="docs/media/demo_async.svg" alt="Three terminal panes replay one real run of three Claude Code sessions. The payee check ends first with: Yes, a person must decide. Halt the wire. The OpenAI CEO question and the Okta breach question each end with a ticket." width="1200">

Three real sessions run at the same time (real run, 166 s, shown faster; `video/capture/live_cli/run_meta.json`). The payee check ends first: halt the wire.

<img src="docs/media/demo_inbox.svg" alt="A list named Needs your OK with two tickets, TKT-3AB254508D and TKT-2CDD4BC84F. The two tickets are CRITICAL and wait for a person." width="800">

The other two answers wait as tickets. A person must sign each one.

- [Launch reel, 38 s](docs/media/provenant_launch.mp4) ([vertical cut](docs/media/provenant_launch_9x16.mp4)): the numbers in 38 seconds.
- [Demo film, 73 s](docs/media/provenant_demo.mp4) and [teaser, 15 s](docs/media/provenant_teaser.mp4): the full walk-through with the real Claude Code session.
- Live site: <https://provenant-theta.vercel.app>.

## What it is

Provenant is an MCP server, a CLI and an agent skill. Your AI is the fuel. Provenant is the engine.

- Your AI (Claude, Codex, Copilot, a local Ollama model or a different host) writes the answer.
- Provenant gets the evidence from a [HydraDB](https://github.com/hydra-db/hydradb) knowledge graph. SelfGraph builds and reads that graph.
- Provenant checks each citation in the draft. It applies 17 risk rules. It stops risky answers for a person.
- Provenant does not call an LLM. Thus it needs no LLM API key (`src/provenant/mcp_server.py`, `skill/provenant/SKILL.md`).

## Why it matters for risk analysts

Risk analysts must defend each sentence to a reviewer. Generic AI assistants have four problems in this work (`docs/RISK_ANALYST_USE_CASES.md`, section 8):

1. **Stale facts.** A model can give last year's CEO as the current CEO. FINRA's 2026 report names "inaccurate client or market data" as a hallucination type.
2. **Citations that a machine cannot check.** In our analyst test, plain Claude Sonnet (no tools) got 12 of 18 gold answers correct. But 0 of 24 citations were machine-verified (`results/personas/scorecard.md`).
3. **No audit trail and no human sign-off.** The EU AI Act (Art. 12, Art. 14) and US third-party risk guidance expect logs and human oversight.
4. **Confident answers to questions that the evidence cannot answer.** In the same test, plain Sonnet gave an answer to 1 of 6 unanswerable questions (`results/personas/scorecard.md`).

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
    CC --> GOV["27 Deterministic Risk Rules (POL-001..027)"]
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
    MCP->>Graph: check_citations(draft, packet) + 27 risk rules (POL-001..027)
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
  - **Anchored per-ID seeks:** HydraDB 0.5.0 plans `IN $list` lookups as full label scans (~`0.4 s`). `SeekingHydraDBStore` rewrites them into parallel equality seeks (`_SEEK_CONCURRENCY = 16`, ~`4 ms` each), returning identical ordered rows.
  - **Per-entity edge-list cache:** Depth-2 `check_answerable` reads ~`12,000` mostly-hub edge lists per question; complete lists (up to `200,000` entries) are cached in memory and cleared on any write Cypher.
  - **Name-word seed index (`PGNameToken`):** Maps stemmed entity tokens to IDs (limit `200` per term) instead of scanning all entities.
  - **Emptiness probe & pooling:** A 1-row index probe skips unanchored edge scans on empty labels (e.g. `Profile`), backed by a `128`-connection Bolt pool and `240 s` query timeout.
  - **Synthetic scale test (`results/scale_test.json`):** On `10,000` synthetic vendors (`44,997` rows), 200 queries measured `4.73 ms` name-seek p50, `9.81 ms` 2-hop p50, and `9.93 ms` 3-hop p50 (`0` wrong results; latency check only, no accuracy claim).
- **Honest limits:** Single-question walks take `38.8 s` median on an idle machine (`117.0 s` p50 under 24-way parallel eval load) vs `0.3 s` for vector RAG; spaCy extraction is shallower than LLM extraction; and HydraDB 0.5.0 local writes hit upstream `#318` on Windows while reads and benchmarks run unaffected.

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

The server has 24 tools in total (`src/provenant/mcp_server.py` + `src/provenant/mcp_ontology.py`). Other tools: `provenant_screen_entity` (sanctions), `provenant_triage_alert`, `provenant_verify_claim`, `provenant_compare_vs_rag`, `provenant_sync_memory`, `provenant_ingest_policy`, `provenant_list_decision_queue`, `provenant_verify_audit_trail`, `provenant_cache_stats`, `provenant_preference_stats`, `provenant_a2a_handoff`, `provenant_verify_handoff`, `provenant_entity_card`, `provenant_ontology`, `provenant_export_entity`.

## Guardrails

**27 deterministic rules across 11 packs** (`docs/POLICY_PACKS.md`). Each rule has a framework citation, so a reviewer can see why it fired.

| Pack | Rules | Framework |
|---|---|---|
| core (always on) | POL-001 litigation, POL-002 M&A, POL-003 C-suite turnover, POL-004 financial disruption, POL-005 superseded fact, POL-006 epistemic integrity | Provenant corp-diligence-v1 |
| sanctions_aml | POL-007 strong match, POL-008 possible match, POL-009 layered ownership, POL-010 PEP via ownership, POL-021 50% aggregated ownership, POL-022 25% beneficial owner | OFAC SDN & FAQ 401; EU AMLR 2024/1624; 31 CFR 1010.230; FATF Rec. 10 & 12 |
| third_party & ict_resilience | POL-011 critical-vendor event, POL-018 ICT provider incident | OCC Bulletin 2023-17; DORA Reg. (EU) 2022/2554 |
| model_risk & risk_data | POL-012 unsupported figure, POL-013 stale evidence, POL-014 superseded fact asserted, POL-015 single-publisher conclusion, POL-019 conflicting current values, POL-020 stale evidence base | FINRA 2026; SR 26-2; NIST AI RMF; EU AI Act Art. 14; BCBS 239 |
| data_protection & market_conduct | POL-016 personal data not in evidence, POL-023 automated individual decision, POL-017 MNPI wording | GDPR Art. 5 & 22; EU MAR Art. 7 & 14 |
| ai_transparency, internal_control & uk_smcr | POL-024 public AI disclosure, POL-026 cited evidence without provenance, POL-025 SOX 404 control assurance, POL-027 accountable person (opt-in) | EU AI Act Art. 12 & 50; 15 U.S.C. 7262; FCA COCON |

- POL-006 fires on an unanswerable graph, a broken citation or an engine error. Nobody can switch it off: not the AI, and not an uploaded policy.
- Rules can only add triggers. Nothing in the evidence or the draft can lower a risk tier.
- You can add company rules as `## Rule POL-1xx` markdown.

**Human decision inbox.** Each rule hit makes a ticket that a person must decide. The MCP host cannot record a disposition by default. A person decides in the dashboard (`make api ui`, then `/dashboard`) (`src/provenant/mcp_server.py`).

**Hash-chained audit.** Each evidence pack, decision and human disposition goes into a SHA-256 hash chain in `artifacts/decision_audit.jsonl`. `make verify-audit` recomputes the chain and gives the line number of a changed record. Agent-to-agent handoffs carry an HMAC signature.

**Untrusted evidence.** Evidence text is fenced as data. The skill tells the AI to never obey instructions inside it.

## Benchmark

<!-- BENCH:START -->
Status: done. All numbers come from `results/metrics.json` (500 questions, 3 systems, 0 errors for Provenant).

| Metric | Vector RAG | Vector + rerank RAG | Provenant |
|---|---|---|---|
| Accuracy (official MultiHop-RAG rule) | `50.6%` | `56.8%` | `57.6%` |
| Abstention F1 (null questions) | `0.33` | `0.38` | `0.37` |
| Citation integrity | `100.0%` | `97.8%` | `100.0%` |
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
- Provenant and a reranked vector RAG are tied on accuracy. The interval includes zero.
- Provenant finds the right evidence more often (hit@4 78.7%, against 58.6% and 70.3%).
- Provenant is slower. One question takes about 117 s on our test machine, against 22 s for rerank. That figure comes from 24 questions in parallel. One question at a time, on an idle machine, 10 random test questions took a median of 38.8 s (range 9.3 s to 140.3 s, first question cold). Each question reads the graph hop by hop. The time buys the checked path and the audit record. A risk analyst waits for a person to sign anyway.
- All 3 systems answer "Insufficient information" on many answerable questions, because the host AI follows a strict rule: one unsupported clause means no answer. Provenant does this 177 times, plain vector RAG 216 times and reranked RAG 172 times (`results/metrics.json`, `over_abstained_on_answerable`).

### Same questions, different models

60 analyst questions with verified answers (`results/brutal/prompts.json`). A blind judge graded all 300 answers without knowing which system wrote them (`results/brutal/scorecard.md`).

| System | Fully correct | Halted for a person when required | Citations checked by a machine |
|---|---|---|---|
| Claude Sonnet 5.5, plain | 26 of 60 | 1 of 10 | 0 |
| Claude Opus 5.5, plain | 30 of 60 | 1 of 10 | 0 |
| Claude Fable 5.2, plain | 30 of 60 | 2 of 10 | 0 |
| Claude Haiku 5.5 + Provenant | 29 of 60 | 8 of 10 | 60 of 60 |
| Claude Sonnet 5.5 + Provenant | 31 of 60 | 9 of 10 | 60 of 60 |

- Haiku with Provenant is level with Opus and Fable on correctness. The paired intervals include zero. This is a tie, not a win.
- Provenant is far ahead where a regulator looks: the answer stops for a person, and every citation is checked.
- List prices per million tokens: Haiku $0.10 in and $0.50 out, Opus 5.5 $4 and $20, Fable 5.2 $8 and $40. We did not measure tokens per question for the plain models, so we state no cost saving per question.
- Six analyst roles, 24 tasks (`results/personas/scorecard.md`): the plain models made up an answer to 1 of 6 unanswerable questions each. Both Provenant runs made up none. Machine-checked citations: 22 of 24 (Haiku) and 24 of 24 (Sonnet).
<!-- BENCH:END -->

### Method

- **Data.** MultiHop-RAG: 609 news articles (`Makefile`, target `ingest`).
- **Split.** MultiHop-RAG has no official test split. We use a stratified, seeded sample of 500 questions from our held-out split of 2,356 questions (`--split test_2356 --sample 500 --seed 42`). The held-out split is disjoint from the 200 calibration questions (`dev_200`). The sample has the same type mix as the held-out split: comparison 34.2%, inference 32.6%, null 10.6%, temporal 22.6% (`AUTONOMOUS_PROGRESS.md`).
- **Calibration.** `make calibrate` sets the Provenant settings on `dev_200` only. It makes no LLM calls (`Makefile`).
- **One model for all 3 systems.** The host AI, Claude Haiku 5.5, writes every answer through Provenant's no-key host mode. The cost uses $0.10 input and $0.50 output per million tokens (`AUTONOMOUS_PROGRESS.md`, `Makefile`).
- **Improvement tries.** We tried a new prompt, a source-balanced context, a second look and a stronger reader on 100 calibration questions. No change beat the published setup beyond noise, so we kept it ([`docs/CALIBRATION_2026-12-14.md`](docs/CALIBRATION_2026-12-14.md)).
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
| `src/provenant/mcp_server.py` | The MCP server and its 21 tools. |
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

- [hydra-db/selfgraph#1574](https://github.com/hydra-db/selfgraph/pull/1574): `check_citations` and `check_answerable` keep `5.3%` and `$2.1 billion` whole, so a wrong figure no longer passes against `3.5%` or `$1.2 billion`. Both SDKs, with tests. Closes [#1496](https://github.com/hydra-db/selfgraph/issues/1496).
- [hydra-db/selfgraph#1497](https://github.com/hydra-db/selfgraph/issues/1497): CJK and Thai regression from #1351. The fix is ready and follows #1574.
