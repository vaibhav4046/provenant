# Prove It submission form: answers

Every number below comes from `results/metrics.json`, `artifacts/`, or the frozen runs. Write them as shown. Do not round them by hand.

## Engineering

**Benchmark: name, link, and split used**

MultiHop-RAG, https://github.com/yixuantt/MultiHop-RAG, held-out test file `test_2356`. The dataset has no official test split. We ran a stratified sample of 500 questions (seed 42). The type mix equals the full split: comparison 34.2%, inference 32.6%, null 10.6%, temporal 22.6%.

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
- Path: HydraDB returned 4 numbered passages plus a relation record that bridges the two Sporting News articles. The answer used the dated evidence.

**How long does `make eval` take, and which API keys does it need?**

- Keys: no Provenant API key. You need HydraDB running (`make up`) and one generation lane. Either the host lane (no LLM API key) or a provider key for your model (for example `GROQ_API_KEY` or `OPENROUTER_API_KEY` in `.env`).
- Time: retrieval dominates. Provenant p50 is 117 s per question under 24-way load. The full 500-question, 3-system run takes hours. The answering waves alone spanned about five hours on 14 December 2026. A spot check (`--sample 20`) takes minutes.

**Reproducibility**

Yes. `make eval` runs `scripts/run_eval.py` on the frozen split and writes `results/metrics.json` and `results/report.md`. The committed report is generated from `metrics.json`. A test fails if the two disagree.

## Go-to-market

**Who pays for this, and roughly how much?**

- Buyer: mid-market PE/VC diligence teams, M&A advisories, and third-party risk teams (5 to 50 analysts). The economic buyer is the managing partner, VP of risk, or chief compliance officer.
- Team Diligence Pod: $299 per seat per month, or $2,500 per month for 10 seats.
- Enterprise: $5,000+ per month with managed connectors.
- These prices are a model from `GTM.md`. They are not signed revenue.

**Did you talk to anyone in this industry? What did they say?**

No. We did not interview or close named customers. We validated the problem against 54 public, sourced items in `docs/PROBLEM_EVIDENCE.md` and competitor pages in `docs/MOAT.md`. We also ran a live test: naked Claude Opus missed 3 of 3 sanctions matches, while Haiku with Provenant caught and held all 3.

**Link to your social post tagging HydraDB**

Draft, to post from @vaibhav4046:

> We built Provenant for the @hydradb hackathon: a zero-API-key MCP risk analyst on HydraDB + SelfGraph.
> 78.8% Hit@4 vs 58.6% for vector RAG on MultiHop-RAG (same Claude Haiku).
> 74,541 OpenSanctions entities in one namespace.
> 0-token abstention, and every [n] citation checked.
> Live demo: provenant-theta.vercel.app
