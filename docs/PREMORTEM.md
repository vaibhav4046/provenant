# Pre-mortem: Provenant has failed (December 2027)

We assume the project failed. We work backwards to find the most likely causes. We test each cause against the evidence we have today (14 December 2026). For each cause we give the weak assumption, the redesign, and an early warning signal. `make health` measures the signals that the product can measure itself.

Status words: **CONFIRMED** = today's evidence shows the risk is real. **OPEN** = no evidence yet. **REDUCED** = a fix is in place and tested.

## 1. The graph did not beat RAG where it counts

- **Story:** Judges and buyers saw no clear accuracy gain. Frontier models already know famous public facts, so a graph adds little on public news.
- **Evidence today: CONFIRMED (partly).** Plain Claude Opus and Fable, with no tools, answered 16 of 18 gold questions in our blind analyst test (plain Sonnet: 12 of 18). These were famous 2023 events.
- **Weak assumption:** "A graph gives higher accuracy on every question."
- **Redesign:**
  - Report results per question type. The graph must win on temporal, multi-hop and unanswerable questions, where vector search is weak.
  - Lead with what only a graph does: superseded facts, abstention at 0 tokens, citations that a machine can check.
  - Test on data that the model has never seen: 2026 sanctions entries, a firm's own files.
- **Early warning:** per-type accuracy gap vs vector RAG below 3 points on the held-out split. Plain-AI accuracy on the brutal suite above 90%.

## 2. Nobody could rerun the numbers

- **Story:** The benchmark used the host AI (no API key). Others could not reproduce the answers, so they did not trust the result.
- **Evidence today: OPEN.** Host mode saves every prompt and every answer by hash. Scoring is deterministic.
- **Weak assumption:** "A result that a person cannot regenerate still counts."
- **Redesign:**
  - Ship `results/host/` (prompts and answers). `make eval` rescores them with no model call.
  - Keep the API path: `make eval` with any LiteLLM model reruns every answer from zero.
  - Publish the stratified split file and its distribution table.
- **Early warning:** a fresh clone gives a different score from `results/metrics.json`.

## 3. It was too slow to use

- **Story:** One question took 20–40 s. Analysts went back to their chat tool.
- **Evidence today: CONFIRMED.** We measured 17–39 s per question on HydraDB 0.5.0 in WSL. One answerability check made about 12,700 edge reads.
- **Weak assumption:** "Graph traversal is fast enough by default."
- **Redesign:**
  - **REDUCED:** per-entity edge and node caches. A warm repeat question takes about 16–20 s, not 35 s. The outputs are identical (tested on 6 questions and 40 sampled reads).
  - Next: push the anchored-seek fix upstream. Precompute hub neighbourhoods. Run HydraDB natively, not in WSL.
- **Early warning:** `prepare_p95_ms` above 15,000 (`make health`). It is in BREACH today.

## 4. A data licence blocked the sale

- **Story:** A bank wanted to buy. The sanctions data was OpenSanctions CC BY-NC 4.0, which forbids commercial use without a paid licence.
- **Evidence today: CONFIRMED.** Our research notes the licence. We use the data only for a non-commercial demo.
- **Weak assumption:** "Free to download means free to sell."
- **Redesign:** For commercial use, load the OFAC SDN list (US government, public domain) or the customer's own licensed list. Keep the loader format-neutral. Say the licence in every report.
- **Early warning:** any paid pilot that uses the OpenSanctions file.

## 5. The rules caused alert fatigue, or missed real risk

- **Story:** Reviewers saw too many false escalations and stopped reading them. Or a pattern rule missed real misconduct.
- **Evidence today: CONFIRMED (once, fixed).** The place "Austin" matched a listed person named Austin and escalated a clean answer. We fixed it: we screen only people (by full name) and companies. A regression test covers it.
- **Weak assumption:** "Deterministic rules are always precise."
- **Redesign:**
  - Measure precision on the brutal suite. It has 10 must-halt cases, 6 must-abstain cases, and look-alike names that must not match.
  - A human still signs every HIGH and CRITICAL finding.
  - Rules carry their regulation citation, so a reviewer can see why a rule fired.
- **Early warning:** `escalation_pct` above 50, `false_positive_close_pct` above 30 (`make health`).

## 6. A young dependency broke

- **Story:** A HydraDB or SelfGraph change broke ingest or queries. Data was lost.
- **Evidence today: CONFIRMED.**
  - A hard stop filled two state files with NUL bytes and damaged the HydraDB store. We wiped the store and reloaded it.
  - SelfGraph main differs from the 0.3.0 PyPI release.
  - Our OSS agent saw HydraDB refuse some write queries.
- **Weak assumption:** "The storage layer is stable."
- **Redesign:**
  - **REDUCED:** atomic writes for the cost ledger and lane usage, with recovery from torn files (tests in `tests/test_torn_state.py`).
  - Pin `selfgraph==0.3.0`.
  - The graph rebuilds from cached extractions with no LLM call (609 articles in about 38 min).
  - All HydraDB access goes through one adapter (`graph_store.py`). Its equivalence checks run against the base queries.
- **Early warning:** `graph_online` false. Ingest warnings rise. A store adapter test fails after an upgrade.

## 7. MCP hosts changed and the install broke

- **Story:** Hosts changed config formats or skill folders. The one-line install stopped working.
- **Evidence today: CONFIRMED (risk).** Codex reads skills from `~/.agents/skills`, not `~/.codex/skills`. VS Code uses a different MCP config shape.
- **Weak assumption:** "MCP is a stable standard for every host."
- **Redesign:** **REDUCED:** a `provenant` CLI gives the same loop through a shell, so any AI that can run a command can use Provenant. Per-host configs are in `skill/provenant/configs/`.
- **Early warning:** a host's release notes change MCP or skill paths. An install smoke test fails.

## 8. Nobody paid

- **Story:** Analysts liked it, but IT blocked local MCP servers. No budget owner said yes.
- **Evidence today: OPEN.** The pricing ($49 per seat for teams) is an assumption. We have no design partner yet.
- **Weak assumption:** "Analysts buy tools."
- **Redesign:**
  - Sell to the budget owner (Head of Risk or Compliance) on audit evidence and human sign-off. These map to SR 26-2, FINRA 2026 and OCC 2023-17 expectations.
  - The open-source core stays free.
  - Before you build more, get five design partners with one measured workflow each.
- **Early warning:** fewer than 2 design partners by end of Q1 2027. Pilots that end with no paid conversion.

## 9. A security gap leaked trust

- **Story:** A document carried a prompt injection, or the AI approved its own decision. One public incident ended adoption.
- **Evidence today: REDUCED.**
  - Evidence is fenced as untrusted data.
  - The MCP host cannot record dispositions (humans decide in the dashboard).
  - POL-006 cannot be switched off.
  - The red-team suite passes 36 of 36.
  - Known limit: cutting the end off the audit log needs an external anchor.
- **Weak assumption:** "The host AI is always well-behaved."
- **Redesign:** Anchor the latest audit hash outside the machine (for example, a daily signed export). Add the brutal-suite injection prompts to CI.
- **Early warning:** any red-team test fails. `audit_chain_ok` false.

## 10. Claims went past the evidence

- **Story:** Launch posts promised "99% analyst replacement". A reviewer found the gap, and credibility was lost.
- **Evidence today: CONFIRMED (risk).** Early drafts used such phrases. We also removed a false "adapter ready" claim for S3, Azure, Slack and Notion.
- **Weak assumption:** "Bold claims win attention."
- **Redesign:** Every public number comes from `results/`. Every claim maps to a file or a test (see the claims list in the README). All text follows ASD-STE100.
- **Early warning:** a claim with no file or test behind it.

## 11. Scope sprawl delayed the core

- **Story:** Video, frontend, policy packs and the preference flywheel took the time. The benchmark was late or weak.
- **Evidence today: CONFIRMED (risk).** At T−19 h the held-out benchmark was still running.
- **Redesign:** The critical path comes first: benchmark → README numbers → video proof beat. Every other feature freezes until the numbers exist.
- **Early warning:** the benchmark is not scored 8 h before the deadline.

## Signals you can watch

| Signal | Where | Limit |
|---|---|---|
| Graph online, audit chain intact | `make health` | must be true |
| Prepare-evidence p95 latency | `make health` | 15,000 ms |
| Citation failure rate | `make health` | 20% (min 20 events) |
| Escalation rate | `make health` | 50% |
| Reviewer false-positive closes | `make health` | 30% |
| Abstention rate | `make health` | 60% |
| Oldest pending ticket | `make health` | 24 h |
| Per-type accuracy vs vector RAG | `results/report.md` | gap ≥ 3 points |
| Brutal-suite pass rate | `results/brutal/` | track each release |
| Design partners | manual | 2 by end of Q1 2027 |
