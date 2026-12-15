# Provenant go-to-market

Every benchmark figure comes from `results/metrics.json`, `results/brutal/scorecard.json`, and `results/brutal_redteam_report.md`. We label planned GTM tactics and pricing assumptions explicitly.

## 1. Beachhead ICP

- **Target segment:** UK and US mid-market PE/VC diligence, M&A advisory, and TPRM teams (5 to 50 analysts).
- **Current stack:** Teams already paying for Claude, ChatGPT, or Copilot plus Obsidian, Notion, GitHub, or deal-room folders.
- **Economic buyer:** Managing Partner, VP of Risk, or Chief Compliance Officer owning regulatory and investment-committee sign-off.
- **Internal champion:** L2 Diligence Associate or Risk Analyst spending 2 to 8 hours per multi-hop counterparty check.
- **Core pain:** Manual alert triage and timeline checks across documents (`69%` verify AI results by hand; `docs/PROBLEM_EVIDENCE.md`).
- **Core fear:** Signing off a deal or vendor after an unflagged lawsuit, acquisition, or CEO change.
- **Core suspicion:** Teams distrust black-box AI wrappers that send private deal data to another third-party SaaS model.
- **Enemy:** Flat vector RAG (misses entity links and superseded facts) plus `$100k+` legacy platforms.

## 2. Value proposition and positioning

**Verify multi-hop counterparty risk against a graph—directly inside the AI you already pay for.**

- Plug Provenant (`HydraDB + SelfGraph`) into Claude, ChatGPT, Copilot, or Ollama over MCP with zero Provenant LLM keys.
- Provenant beats plain vector RAG by `+7.0` accuracy points (`57.6%` vs `50.6%`, 95% CI `+2.6` to `+11.4`).
- Provenant finds the right articles at `78.8%` hit@4 vs `58.6%` for vector RAG (`70.3%` reranked).
- Provenant checks `100.0%` of citations (`0` errors in `500` questions) and enforces `POL-001`–`POL-050` risk holds automatically.

## 3. Pricing and unit economics

Measured benchmark cost is `$0.00034` per query (`results/metrics.json`) using Claude Haiku (`$0.10/M` input, `$0.50/M` output). In MCP mode, Provenant calls `0` LLMs (`$0` Provenant inference spend) and caps evidence packets at `1,500` tokens. Unanswerable queries stop before generation at `0` LLM tokens (`0/6` unanswerable hallucinations in `results/personas/scorecard.md`).

Packaging tiers (planned assumptions; zero paying customers yet):

| Tier | Planned price | What it includes |
|---|---|---|
| Local OSS / Solo | Free | Self-hosted HydraDB, `provenant-mcp`, CLI, Obsidian/GitHub sync, `POL-001`–`POL-050`, SHA-256 audit log |
| Team Diligence Pod | `$299`/seat/mo or `$2,500`/mo (10 seats) | Shared Decision Inbox, custom `POL-1xx` packs, Turbo auto-clear, air-gapped Docker deploy |
| Enterprise Sovereign | `$5,000+`/mo | S3/Azure/Slack/Notion connectors, licensed sanctions feeds, offline DPO export from `preference_pairs.jsonl` |

**Illustrative 20-to-1 Maker-Checker Pod ROI (model assumption, not measured customer data):**

| Workflow model | Manual L1/L2 hours/week | Tool / seat cost | Audit evidence |
|---|---|---|---|
| Baseline (20 analysts checking by hand) | High manual triage | Existing AI seats only | Unverified chat logs |
| 19 AI-assisted makers + 1 Decision Lead + Provenant Pod | AI drafts from fenced packets; lead signs tickets only | `$2,500`/mo pod + `$0.00034`/query | `100%` checked citations + SHA-256 chain |

## 4. Phase 1: First 10 customers (design-partner playbook)

We target `10` founding design partners through warm founder, investor, and risk-lead networks with zero ad spend.

1. **Run discovery first.** Load one anonymized deal-room or vendor watchlist folder live with the team.
2. **Measure one metric.** Track weekly reviewer citation corrections and time spent checking superseded facts.
3. **Require licensed lists for production.** Demo data uses OpenSanctions (`74,541` entities, `CC BY-NC 4.0`); paid pilots load OFAC SDN.
4. **Convert on verified evidence.** Deliver `make verify-audit` chain output, then propose a paid Team Pod pilot.

## 5. Phase 2: Customers 11 to 100 (zero-ad outreach)

Three repeatable, non-spam outbound loops:

1. **Social warmup then feedback DM.** Engage on risk leaders' posts first, then ask for blunt feedback on one open-source fix.
2. **Value-first risk tear-down.** Run Provenant on public filings for a prospect's vendor and send a 1-page timeline brief.
3. **Dual-stakeholder Loom outreach.** Send a 90-second video comparing vector RAG vs Provenant's path and `POL-001` hold to two firm leaders.

## 6. Living landing page and feedback loop

We treat `/` (connect dock and proof cards) as a live validation surface for host demand across Claude, Copilot, and Ollama. Design-partner objections feed directly into `policies/`, `skill/provenant/`, and weekly copy updates.

## 7. Phase 3: Scaling past 100 customers

1. **Story-led proof library.** Publish real before/after diligence case studies once partners sign off on public naming.
2. **Onboarding-embedded referrals.** Offer 1 credited month to both teams after 30 days of verified audit-chain usage.
3. **Pain-first public tear-downs.** Share weekly public examples where vector RAG misses superseded facts, while customer `preference_pairs.jsonl` builds local DPO alignment.
