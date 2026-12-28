# We Made Claude Haiku Beat Naked Claude Opus on Financial Risk Diligence—Using HydraDB and SelfGraph

Provenant gives a cheap AI model a dated knowledge graph, deterministic citation checks, and human sign-off gates (`results/metrics.json`, `results/brutal/scorecard.json`).

**Companion video:** Attach `video/out/provenant_16x9_v6.mp4` (`153.0 s`, 1080p, one-take live capture).

## 1. The 26-second proof: Opus alone vs. Haiku + Provenant

We ran one unedited, real-time test on five risk-analyst checks (`video/capture/v6/COMPARE.md`). Three were sanctions checks and two were court questions absent from our graph.

- **Claude Opus alone (no tools, `15 s`):** Said "memory only" on every item and advised a human to verify. It missed all `3` sanctions matches and named `0` machine-checkable sources.
- **Claude Haiku + Provenant (`26 s`):** Named exact OpenSanctions lists (`OFAC SDN`, `UK FCDO`, `US CSL`) for all `3` matches and halted them. It returned `"Insufficient information"` on both missing court questions and opened `2` tickets (`TKT-ECC1DB9B52`, `TKT-85B8734447`).

You do not fix risk hallucinations by waiting for a larger model. You fix them with a versioned graph, zero-token abstention, and hard policy holds.

## 2. Why vector RAG breaks (and what `make eval` proved)

Vector search finds passages that look similar. It cannot walk entity chains across articles or flag when a newer report retired an older fact.

We tested Provenant against plain vector RAG and reranked RAG on `500` held-out MultiHop-RAG questions using the exact same Claude Haiku model (`results/metrics.json`):

| System (same corpus, same Claude Haiku) | Hit@4 | Official accuracy | Citation integrity |
|---|---|---|---|
| Plain Vector RAG | `58.6%` | `50.6%` | `100.0%` |
| Reranked Vector RAG | `70.3%` | `56.8%` | `97.8%` (`6` errors) |
| Provenant (HydraDB + SelfGraph) | `78.8%` | `57.6%` (`+7.0` vs vector) | `100.0%` (`0` errors) |

Provenant finds the right multi-hop articles `20.1` points more often than vector RAG and `8.5` points more often than reranked RAG.

On `60` analyst questions graded blind (`results/brutal/scorecard.json`), Haiku + Provenant matched plain Opus (`29/60` vs `30/60`). An AI judge graded its halting `8/10` against `1/10`, but its own HALT order fired on only `2` of those `10` and on `38` of `50` others. Machine-checked citations were `60/60` vs `0/60`.

## 3. Under the hood: HydraDB and SelfGraph

- **Zero-cost ingest (`proofgraph`):** `609` articles run through cached spaCy NER (`$0`) into SelfGraph `insert(contradiction="supersede")`, producing `21,576` entities in `2,309.7 s` (`artifacts/ingest_report_proofgraph.json`).
- **Dated edges:** Newer facts mark older edges `is_current=false` so both current and as-of-date queries work.
- **Live sanctions (`sanctions`):** `74,541` OpenSanctions entities loaded into HydraDB in `49.8 s` (`1,496.8` entities/s, `artifacts/sanctions_load_report.json`).
- **Anchored seeks (`src/provenant/graph_store.py`):** Rewriting `IN $list` scans (`~0.4 s`) into parallel equality seeks cut Bolt reads to `~4 ms` with identical rows.
- **Synthetic scale test (`results/scale_test.json`):** On `10,000` synthetic vendors, 2-hop median latency took `9.81 ms` with `0` wrong results.

## 4. Honest numbers and what fought us

- **Retrieval-to-answer tie with rerank:** Provenant leads vector RAG (`+7.0` points, 95% CI `+2.6` to `+11.4`). It ties reranked RAG (`57.6%` vs `56.8%`).
- **Latency wall:** A `20`-question retrieval probe took `25.3 s` median per question cold (`29.5 s` mean, `46.4 s` p95) and `2.4 s` warm. The 500-question benchmark p50 is `117.0 s`. `check_answerable` reads ~`12,000` edge lists over Bolt.
- **Upstream boundaries:** HydraDB 0.5.0 local writes hit upstream `#318` on Windows, while reads and benchmarks run unaffected (`docs/ENGINEERING_NOTES.md`).
- **Security suite:** `36/36` adversarial guardrail and persona tests pass (`results/brutal_redteam_report.md`).

## 5. Why buyers want a zero-key MCP engine

Risk teams already pay for Claude, ChatGPT, or Copilot. Provenant connects via MCP (`claude mcp add provenant -- provenant-mcp`) with zero Provenant LLM keys. High-risk hits lock tickets in the Decision Inbox and write a SHA-256 audit chain (`artifacts/decision_audit.jsonl`).

## 6. Giving back upstream to SelfGraph

Building Provenant uncovered two real bugs in `hydra-db/selfgraph`, both approved by maintainer `@arrry-hydraDB`:

- **PR #1574 (closes `#1496`):** Keeps decimal and grouped numbers (`5.3%`, `$2.1 billion`) whole in Python and TypeScript citation checks.
- **PR #1640 (closes `#1497`):** Fixes unspaced CJK and Thai runs plus `。！？` sentence stops across both SDKs.

## 7. Run it yourself

```bash
git clone https://github.com/vaibhav4046/provenant
cd provenant
make up && make ingest && make eval-host
```

## Companion launch post

```text
We tested Claude Opus alone against Claude Haiku + Provenant (HydraDB + SelfGraph) on 5 live risk checks.
- Opus alone (15 s): missed all 3 sanctions matches, 0 machine-checked sources.
- Haiku + Provenant (26 s): caught all 3 OpenSanctions lists (74,541 entities), refused missing court facts, locked 2 tickets.

On 500 MultiHop-RAG questions (same Haiku model):
- 78.8% Hit@4 vs 58.6% Vector RAG (+20.1 pts) and 70.3% Reranked (+8.5 pts)
- 57.6% accuracy vs 50.6% Vector RAG (+7.0 pts)
- 100.0% citation integrity (0 errors) + 36/36 red-team pass
- 2 upstream SelfGraph bug-fix PRs (#1574, #1640)

Full breakdown and reproducible repo: https://github.com/vaibhav4046/provenant
```
