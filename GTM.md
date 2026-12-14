# Provenant go-to-market

Written in ASD-STE100 Simplified Technical English. Each fact has a source file. Prices and market sizes are assumptions, and this file labels them as assumptions. Benchmark numbers come from `results/metrics.json` (`scripts/fill_verify.py`).

## 1. Ideal customer profile (ICP)

**Users.** Analysts who must defend each sentence of a memo to a reviewer (`docs/RISK_ANALYST_USE_CASES.md`):

- third-party and vendor risk (TPRM) analysts
- KYC, KYB and AML due-diligence analysts (adverse media, sanctions, PEP)
- compliance L1 alert-triage analysts
- credit analysts who cover companies and counterparties
- M&A and transaction-diligence teams

**Buyer.** The Head of Risk or the Head of Compliance. This person owns the budget and the audit findings (`docs/PREMORTEM.md`, cause 8).

**Champion.** An analyst who got a wrong answer from a chat assistant, for example a CEO who left last quarter.

## 2. The pain

Sources: `docs/RISK_ANALYST_USE_CASES.md` (sections 1, 7 and 8), `results/personas/scorecard.md`.

1. **Stale facts look current.** CEOs change, companies merge, lawsuits close. FINRA's 2026 oversight report names "inaccurate client or market data" as a hallucination type.
2. **Multi-hop links are missed.** Example TPRM question: "Is any owner or parent of this vendor on a sanctions list?". The answer needs facts from several documents, joined on entities.
3. **Citations cannot be checked.** In our analyst test, plain Claude Sonnet (no tools) got 17 of 18 gold answers correct. But 0 of 24 citations were machine-verified.
4. **No record and no named human.** An examiner must see why an alert was closed. The EU AI Act (Art. 12, Art. 14), FINRA 2026 and OCC Bulletin 2023-17 expect logs, monitoring records and human oversight.
5. **Answers without evidence.** Plain Sonnet gave an answer to 1 of 6 questions that the evidence could not answer.

The plain AI was correct on famous facts. Thus we do not sell "more accuracy" on public news. We sell proof: checked citations, superseded facts, abstention, human sign-off and an audit chain (`docs/PREMORTEM.md`, cause 1).

## 3. Wedge

**"Proof for each answer from the AI that you already use."**

- Analysts already use Claude, Copilot, Codex or a different assistant. Provenant does not replace that AI. It connects over MCP or a CLI with no LLM API key (`README.md`).
- Provenant sends no data to an LLM provider. This can make the security review easier.
- **First workflow: vendor and counterparty change monitoring.** The question is "What changed about this company since the last review?". The TPRM guidance expects ongoing monitoring of critical vendors (`docs/RISK_ANALYST_USE_CASES.md`, section 1). Provenant already has the parts:
  - `make sweep` runs a watchlist sweep and reports only new adverse findings.
  - Superseded edges and `as_of` reads show what changed and when.
  - POL-011 fires on an event for a vendor on the tenant's critical list (`docs/POLICY_PACKS.md`).
- **Second workflow: L1 alert triage.** `provenant_triage_alert` clears subjects with no adverse path at 0 LLM tokens. It sends rule hits to the Decision Inbox (`src/provenant/mcp_server.py`).
- Expand to full memo drafting after the partner trusts the first workflow.

## 4. Proof points

| Claim | Status | Source |
|---|---|---|
| Accuracy vs vector RAG, by question type | `57.6%`, `50.6%` | `results/report.md` |
| Abstention on unanswerable questions | `0.37` | `results/metrics.json` |
| Citations that resolve to real evidence | `100.0%` | `results/metrics.json` |
| Cost per question in the benchmark | `$0.00034` | `results/metrics.json` |
| Analyst test, with Provenant | `22/24` | `results/personas/scorecard.md` |
| Analyst test, plain Sonnet | 17/18 gold correct, 0/24 machine-verified citations | `results/personas/scorecard.md` |
| Sanctions index | 74,541 entities in HydraDB (CC BY-NC 4.0, non-commercial) | `artifacts/sanctions_load_report.json` |
| 17 rules with framework citations | done | `docs/POLICY_PACKS.md` |
| Red-team suite | 36 of 36 pass | `docs/PREMORTEM.md`, cause 9 |
| Provenant's own LLM spend in MCP mode | none: the customer's AI writes the answer | `src/provenant/mcp_server.py` |

## 5. Pricing (assumptions to test)

All prices here are assumptions. No customer has confirmed them (`docs/PREMORTEM.md`, cause 8).

- **Open-source core: free.** MCP server, CLI, skill, HydraDB graph, rules, audit chain. This is the distribution channel.
- **Team: $49 per seat per month (assumption).** Shared Decision Inbox with sign-off roles, custom policy packs, SSO, hosted memory sync.
- **Regulated or VPC: annual licence (assumption).** Audit export, retention controls, on-premises HydraDB.
- **Commercial sanctions data.** The demo uses OpenSanctions (non-commercial licence). A paid plan must use the OFAC SDN list or the customer's licensed list (`docs/PREMORTEM.md`, cause 4).

## 6. Design-partner plan

Goal: five design partners. Each partner has one measured workflow. We build no more features before we have them (`docs/PREMORTEM.md`, cause 8).

1. **Find.** Contact TPRM, KYB and compliance teams at banks and fintechs. Start with the Head of Risk or Compliance, not the analyst.
2. **Scope.** Agree on one workflow: vendor change monitoring or L1 alert triage. Agree on one metric before the pilot starts, for example corrections that the reviewer makes to memos each week.
3. **Set up.** Load the partner's own documents and watchlist. Use the partner's licensed sanctions list. Connect the AI that the partner already uses.
4. **Run.** The analyst uses the Provenant loop. A named person decides each ticket in the Decision Inbox. `make health` tracks escalation rate, false-positive closes and latency.
5. **Measure.** Compare the metric with the baseline. Give the partner the audit chain and `make verify-audit` output.
6. **Convert.** Offer the Team or Regulated plan. Record the reason if the partner does not pay.

Early warning: fewer than 2 design partners by the end of Q1 2027 (`docs/PREMORTEM.md`, signals table).

## 7. Motion

1. **Open-source credibility first.**
   - Publish the benchmark harness, the split file and the saved host answers. Anyone can rescore with `make eval-host` or rerun with `make eval` (`docs/PREMORTEM.md`, cause 2).
   - Send fixes upstream. We filed [hydra-db/selfgraph#1496](https://github.com/hydra-db/selfgraph/issues/1496) and [hydra-db/selfgraph#1497](https://github.com/hydra-db/selfgraph/issues/1497).
2. **Content.** The X article (`docs/X_ARTICLE_DRAFT.md`) and the launch film (`video/BRIEF_AND_SCRIPT.md`). Both use only measured numbers.
3. **Land with seats. Expand with watchlists.** Monitoring is a recurring task that a partner can measure.

## 8. Risks

The full list, with evidence and warning signals, is in [docs/PREMORTEM.md](docs/PREMORTEM.md). The main risks for go-to-market:

| Risk | Status | What we do |
|---|---|---|
| The graph does not beat RAG where it counts (cause 1) | Confirmed in part | Report per question type. Lead with superseded facts, abstention and checked citations. Test on data that the model has not seen. |
| Nobody can rerun the numbers (cause 2) | Open | Ship saved prompts and answers. Keep the API rerun path. |
| Too slow to use (cause 3) | Confirmed | Caches are in place. Next: upstream the seek fix and run HydraDB natively. |
| A data licence blocks the sale (cause 4) | Confirmed | Use OFAC SDN or the customer's licensed list for paid use. |
| Alert fatigue or missed risk (cause 5) | Confirmed once, fixed | Measure rule precision. A person signs each HIGH and CRITICAL finding. |
| MCP hosts change and the install breaks (cause 7) | Confirmed risk | The CLI gives the same loop. Per-host configs are in `skill/provenant/configs/`. |
| Nobody pays (cause 8) | Open | Sell to the budget owner on audit evidence. Get five design partners first. |
| Claims go past the evidence (cause 10) | Confirmed risk | Each public number comes from `results/`. All text follows ASD-STE100. |
