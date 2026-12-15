# Prove It submission form: answers

Every number below comes from `results/metrics.json`, `artifacts/`, or the frozen runs. Write them as shown. Do not round them by hand.

## Engineering

**Benchmark: name, link, and split used**

MultiHop-RAG, https://github.com/yixuantt/MultiHop-RAG, held-out test file `test_2356`. The dataset has no official test split. We ran a stratified sample of 500 questions (seed 42). The type mix is close to the full split (comparison 34.2%, inference 32.6%, null 10.6%, temporal 22.6% in our sample): comparison 34.2%, inference 32.6%, null 10.6%, temporal 22.6%.

**Why this benchmark fits your use case**

It has 609 real news documents and gold answers. It needs links across documents, not one passage. Question types match risk work: comparison, inference, temporal change, and questions with no answer. A risk analyst asks the same shapes: who owns whom, what changed, and what is not recorded.

**LLM used for both systems (exact model and version)**

Claude Haiku 5.5, lane `host/claude-haiku-5-5`. Temperature 0. Max 512 output tokens. Context budget 3,200 tokens. All three systems use this same model and the same citation checker. The contract is recorded in `results/metrics.json` (`meta.contract`).

**Vector RAG baseline setup**

- Embedding model: `BAAI/bge-base-en-v1.5`, local, 768 dimensions, FAISS index.
- Chunking: 512 tokens per chunk, 64-token overlap (3,365 chunks).
- Top-k: 6 chunks.
- Reranked baseline: same index, then a rerank step.
- No per-system tuning. All three systems share the same text, the same generator, and the same checker.

**Results: HydraDB vs vector RAG**

500 questions, test_2356 sample, seed 42.

| System | Accuracy | Hit@4 | Cost per question | Latency p50 per question |
|---|---|---|---|---|
| Vector RAG | 50.6% | 58.6% | $0.000344 | 0.26 s |
| Reranked RAG | 56.8% | 70.3% | $0.000344 | 22.3 s |
| Provenant (HydraDB + SelfGraph) | 57.6% | 78.8% | $0.000345 | 117.0 s |

- Provenant minus Vector RAG: +7.0 points (95% CI +2.6 to +11.4).
- Provenant minus Reranked RAG: +0.8 points (95% CI -3.2 to +4.8). This is a tie on accuracy.
- Hit@4 is the real retrieval win: +20.1 points over Vector RAG and +8.5 over Reranked.
- Latency is the weak point. We report it plainly.

**What the graph did that a vector index could not**

1. Multi-hop joins. 609 articles became 21,576 entities with shared-entity edges. Retrieval walks company to person to event. Flat chunks cannot follow a link that no single passage contains.
2. Temporal truth. `contradiction="supersede"` retires an old edge but keeps its date. "Who is CEO now" and "who was CEO on 18 November" both answer.
3. Zero-token abstention. `check_answerable` tests graph connectivity before any LLM call. Null-query accuracy was 100%.
4. Citation check. Every `[n]` in a draft is checked against the exact records retrieved.
5. Sanctions graph. A second namespace holds 74,541 real OpenSanctions entities. `provenant_screen_entity` reads it.

**One question RAG got wrong and you got right**

- Question (q0140, temporal): "After the Sporting News report on Tyreek Hill's chances of achieving 2,000-plus receiving yards published on December 5, 2023, and the Sporting News report on Tyreek Hill being the league's leading receiver published on December 7, 2023, was there a change in the portrayal of Tyreek Hill's performance?"
- Gold answer: No.
- Vector RAG: "Insufficient information." Reranked RAG: "Insufficient information."
- Provenant: "No."
- Path: HydraDB returned 4 numbered passages plus 23 relation records that bridge the two Sporting News articles. The answer used the dated evidence.

**How long does `make eval` take, and which API keys does it need?**

- Keys: no Provenant API key. You need HydraDB running (`make up`) and one generation lane. Either the host lane (no LLM API key) or a provider key for your model (for example `GROQ_API_KEY` or `OPENROUTER_API_KEY` in `.env`).
- Time: retrieval dominates. Provenant p50 is 117 s per question. The full 500-question, 3-system run takes hours. The answering waves alone spanned about five hours on 14 December 2026.
- Fast paths: `make eval-smoke` runs all systems on the 200-question dev split. `scripts/run_eval.py --sample 20 --seed 7` gives a spot check in minutes.

**Reproducibility**

Yes. The committed table is the 500-question sample: `scripts/run_eval.py --split test_2356 --sample 500 --seed 42`. `make eval` runs the full test_2356 split and all_2556, and writes `results/metrics.json` and `results/report.md`. The report is generated from `metrics.json`, and a test fails if they disagree.

## Go-to-market

**Who pays for this, and roughly how much?**

- The buyer: mid-market PE/VC diligence teams, M&A advisories, and third-party risk teams, 5 to 50 analysts. The economic buyer is the managing partner, the VP of risk, or the chief compliance officer. The champion is an L2 diligence associate who stitches timelines by hand today.
- The pain has a price. A missed sanction is a regulatory breach. A stale fact can sink a deal. Public list prices show the market already pays: AlphaSense is widely quoted at $45k to $125k a year, Vectara lists $100k to $500k a year, and Hebbia estimates run $3k to $15k per seat a year. Harvey averages several hundred dollars per user per month.
- Our price: Team Diligence Pod at $299 per seat per month, or $2,500 per month for 10 seats. Enterprise is $5,000+ per month with managed connectors. That is 1% to 5% of the legacy platforms, and it plugs into the Claude, Copilot, or ChatGPT licence the firm already pays for.
- The wedge: zero Provenant API key. The firm keeps its own model and its own data.
- Honest label: these prices are a model in `GTM.md`. Revenue is zero. No buyer has signed yet.

**Did you talk to anyone in this industry? What did they say?**

No named customer interviews yet. We did not invent any. What we did instead:

- We collected 54 public, sourced problem items across five analyst personas (`docs/PROBLEM_EVIDENCE.md`).
- We read competitor product and pricing pages for the comparison in `docs/MOAT.md`.
- We ran the live test: naked Claude Opus missed 3 of 3 sanctions matches, while Haiku with Provenant caught and held all 3. The capture is in `video/capture/v6`.
- We built and shipped the product: GitHub repo, Vercel site, MCP server, 74,541 OpenSanctions entities.

The next step is 10 design-partner calls. We will report what they say, not what we hope they say.

**Link to your social post tagging HydraDB**

Draft, to post from @vaibhav4046:

> We built Provenant for the @hydradb hackathon: a zero-API-key MCP risk analyst on HydraDB + SelfGraph.
> 78.8% Hit@4 vs 58.6% for vector RAG on MultiHop-RAG (same Claude Haiku).
> 74,541 OpenSanctions entities in one namespace.
> 0-token abstention, and every [n] citation checked.
> Live demo: provenant-theta.vercel.app

## Target customer profiles (mid-market)

The product ships six analyst personas (`results/personas/tasks.json`). Each is a real risk role.

| Persona | Work today | What Provenant adds | Who signs |
|---|---|---|---|
| `tprm_analyst` | Vendor questionnaires, sub-processor chains | Graph closure over 3rd and 4th parties, DORA evidence | Head of TPRM |
| `kyc_aml_analyst` | Slow KYC and sanctions checks | Screening over 74,541 OpenSanctions entities, 0-token abstention | Head of financial crime |
| `credit_analyst` | Solvency and concentration review | Sourced filings with exact dates | Credit risk lead |
| `early_warning_analyst` | Watches for changes | Superseded facts with old and new dates | Head of monitoring |
| `ma_diligence_associate` | 2 to 8 hours per case | One checked path per claim | Managing partner |
| `l1_compliance_triage` | 70%+ false positives | Deterministic triage plus a human Decision Inbox | Chief compliance officer |

- Firm size: 5 to 50 analysts.
- Price model: Team is $299 per seat per month. Enterprise is $5,000+ per month.
- Honest label: these prices are a model (`GTM.md`), not signed revenue.
- Feedback loop: we log client objections as preference pairs and update the policy packs. We have no named design partners yet.
