# Provenant: 11 papers → harness spec (zero training today, DPO/LoRA-ready)

Goal: automate the analyst's work loop end to end, keep one accountable human on the decisions that matter, and turn
every human correction into training data a firm can use later. No model is trained during the hackathon.

## The honest target

"Replace 99% of the analyst" is not something we can claim. What we can build and **measure**:

- **Automation rate** = share of task steps an analyst would do (find sources, join facts across documents, check
  dates, check citations, draft the memo, route the decision) that Provenant + the host AI complete with no human edit.
  Measured on the persona suite (`results/personas/`), same tasks, plain AI vs AI + Provenant.
- **Human time per decision** = what is left for the human: one approve/reject with the evidence path already laid out.
- **Error rate that reaches the user** = wrong or stale answers that were *not* stopped. Target: 0 on the suite.

Accountability stays human for POL-001..006 escalations. That is a regulatory requirement (model-risk guidance such as
SR 11-7 expects human oversight), and it is the product: the AI does the work, a person signs.

## Design constraint that changes the pasted plan

Provenant never calls an LLM itself (zero API keys). So every "model step" below is either deterministic code in
Provenant, or a prompt Provenant **hands to the host AI** (Claude, Codex, Copilot…) through MCP, whose output
Provenant then checks deterministically. Paths are `src/provenant/…` (there is no `src/proofgraph/`).

## Paper → lever → where it lives

| # | Paper | Lever in Provenant | Status / file |
|---|---|---|---|
| 1 | Attention (2017) | Small, dense context: HydraDB path + numbered records within a token budget, not a 10k-token chunk dump | exists: `harness.render_packet`, `ProvenantSystem` budget; measured as tokens/question in `results/metrics.json` |
| 2 | Scaling laws (2020) | Spend tokens only where uncertainty is: compute tier per call | **new**: `cascade.py` `compute_tier()` |
| 3 | Chinchilla (2022) | Compute-optimal routing: 0-token abstain/cache before any model call; small packet for routine; challenger only on risk | **new** tiers T0–T3, logged per call |
| 4 | GPT-3 few-shot (2020) | 3 static exemplars (multi-hop cite, superseded date, abstain) in a byte-identical prefix | **new**: `prompt_contract.py` |
| 5 | Chain-of-thought (2022) | Graph-constrained steps `PathTrace → TemporalCheck → CitedVerdict`; every step cites `[n]` | **new**: contract + check in `verify_and_commit` |
| 6 | RAG (2020) | Graph-RAG over versioned HydraDB (superseded edges, as_of reads, answerability check) | exists: SelfGraph + HydraDB |
| 7 | ReAct (2022) | Bounded tool loop: check_sources → prepare_evidence → synthesize → verify_and_commit; ≤3 hops, ≤1 revision, 10 s query timeout | hops exist (`MAX_HOPS`); **new**: revision cap + timeout |
| 8 | RLHF (2022) | Every human disposition becomes a preference record | **new**: `preference_logger.py` |
| 9 | Constitutional AI (2022) | Executable constitution POL-001..006 (deterministic) + one challenger pass by the host AI, filtered by code | rules exist (`governance.py`); **new** challenger hand-off |
| 10 | DPO (2023) | `make export-dpo`: TRL-format (prompt, chosen, rejected) pairs, PII/secret stripped, train/val split | **new**: `scripts/export_dpo_dataset.py` |
| 11 | LoRA (2021) | Per-tenant isolation of voice, policies and preference data, so one frozen base model can take a per-firm adapter later | partly exists (`config/executive_voice.json`, `policies/custom/`); **new**: `tenant_id` on records |

## 1. Prompt contract (`src/provenant/prompt_contract.py`) — papers 1, 4, 5

Order of the packet the host AI receives:

1. **Static block A**: role, `<untrusted_evidence>` fence rule, one-line summary of POL-001..006.
2. **Static block B**: three exemplars, ≤ 280 tokens total:
   - multi-hop: `PathTrace: A -[ACQUIRED]-> B [1]; B -[SUED_BY]-> C [2]` → `CitedVerdict: … [1][2]`
   - temporal: `TemporalCheck: CEO_OF X [1, 2023-03-01] superseded by CEO_OF Y [2, 2023-11-20]`
   - abstain: no connecting path → `Answer: Insufficient information.`
3. **Dynamic block (last)**: voice rule, temporal alerts, numbered records, question.

Today the temporal alerts sit before the records but after the static rules; they move into the dynamic block so
blocks A+B are byte-identical across calls (a unit test hashes them).

Honest note on caching: hosted providers only cache prefixes above a minimum length (around 1,024 tokens on the
major APIs), so a ~400-token static prefix mainly helps local servers with prefix caching (vLLM, llama.cpp). We report
it as "cache-ready", not as a measured saving.

Graph-constrained steps: the draft must contain `PathTrace`, `TemporalCheck`, `CitedVerdict` lines, and every
`PathTrace`/`TemporalCheck` line must cite at least one `[n]` that resolves. A step with no citation fails
`verify_and_commit` with reason `ungrounded_step`. Free-text drafts without the steps still work (backward
compatible) but are marked `contract: "loose"`.

## 2. Compute tiers + bounded loop (`src/provenant/cascade.py`) — papers 2, 3, 7, 9

`compute_tier(prep, flags) -> str`, logged as `compute_tier` on every MCP call in the existing usage table
(`store.log_usage`), plus `llm_tokens_spent_by_provenant: 0` always.

| Tier | When | What happens | Provenant LLM tokens |
|---|---|---|---|
| T0_ZERO_TOKEN | not answerable (POL-006), clean triage (no adverse edge), or epoch-cache hit | answer/abstain from graph or cache | 0 |
| T1_SINGLE_PASS | low risk, no superseded edge | host AI writes once, citations checked | 0 (host spends) |
| T2_CHALLENGER | any POL hit at MEDIUM+ or superseded edge count > 0 | `verify_and_commit` returns `challenge_prompt`; host AI critiques its own draft against cited records + POL ids; Provenant keeps only objections that cite a resolving `[n]` or a real `POL-xxx`; at most 1 revision | 0 |
| T3_HUMAN | non-bypassable escalation | Decision Inbox ticket holds maker draft, challenger objections kept, HydraDB path; human approves/rejects | 0 |

Bounded loop invariants (enforced in code, tested): `max_hops ≤ 3` (exists), `max_revisions ≤ 1` per bundle
(second revision → `HALT_FOR_HUMAN_DECISION`), `query_timeout ≤ 10 s` around graph calls (timeout → fail closed,
POL-006).

## 3. Preference logger (`src/provenant/preference_logger.py`) — papers 8, 10, 11

Appends to `artifacts/preference_pairs.jsonl` on three real events:

- **A, citation repair**: a bundle's draft fails citations, a later draft for the same bundle passes.
- **B, challenger revision**: T2 objections kept, revised draft passes.
- **C, human disposition**: reviewer approves or rejects a ticket with a rationale.

Record (TRL DPO format plus provenance):

```json
{"tenant_id": "default", "role_adapter": "risk_diligence_l2", "source_event": "citation_repair",
 "prompt": "<static prefix + dynamic packet>", "chosen": "<verified draft>", "rejected": "<failed draft>",
 "triggered_policies": ["POL-005"], "audit_record_hash": "<sha256 of the audit record>",
 "timestamp_utc": "2026-12-14T00:00:00Z"}
```

- `scripts/export_dpo_dataset.py` (`make export-dpo`): validate schema, strip emails/phones/key-like strings, dedupe,
  deterministic 90/10 split, print counts. Prints that training is an offline step on the customer's own hardware.
- MCP `provenant_preference_stats` [READ_ONLY]: counts by event, tenant, policy.
- `tests/test_preference_flywheel.py`: events A, B, C each emit a valid record linked to an audit hash; a planted
  fake key is stripped.

## 4. Docs

- `docs/SCIENTIFIC_ARCHITECTURE.md`: one page, each paper → file path → test name. Only rows whose test passes.
- `GTM.md`: "Self-improving moat": every sign-off builds the firm's private preference dataset; a per-firm adapter
  can be trained offline later. Stated as roadmap, not as a shipped result.

## Out of scope today

Training any LoRA/DPO checkpoint; changing `make eval` code or prompts (the benchmark stays frozen and fair).

## How we will show it

- Persona suite: same analyst tasks, plain AI vs AI + Provenant, real transcripts in `results/personas/`.
- Tier histogram from the usage log: how many calls cost 0 tokens.
- One preference record created live from a human disposition in the dashboard.
