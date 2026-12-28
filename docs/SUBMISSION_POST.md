**Provenant: answers a risk analyst can show to an auditor**

Industry: finance and risk intelligence (news and intel). Built on HydraDB + SelfGraph.

**What it is.** A zero-key MCP server, CLI and skill. Your AI writes the answer. Provenant gets the evidence from the graph, checks every citation, applies risk rules, and holds a risky answer until a person signs. Every step goes into a hash-chained audit log.

**Benchmark.** MultiHop-RAG, 609 news articles, 500 held-out questions (seeded, stratified; the dataset has no official test split). One LLM for all systems: Claude Haiku 5.5.

| | Vector RAG | Vector + rerank | Provenant |
|---|---|---|---|
| Accuracy (official rule) | 50.6% | 56.8% | 57.6% |
| Right evidence found (hit@4) | 58.6% | 70.3% | 78.7% |
| Citation integrity | 100% | 97.8% | 100% |
| Cost per question | $0.00034 | $0.00034 | $0.00034 |
| Latency p50 | 0.3 s | 22.3 s | 117 s (39 s one at a time) |

Provenant minus vector RAG: +7.0 points (95% CI +2.6 to +11.4). Against reranked RAG it is level.

**What a vector index cannot do.** 60 analyst questions: an AI judge graded Provenant's halting 8 to 9 in 10, and plain Sonnet, Opus and Fable 1 to 2 in 10. The tool's own HALT order fired on only 1 to 2 of those 10, and on 37 to 38 of the 50 others. 60 of 60 citations machine-checked, against 0.

**Rerun it.** `make data && make ingest && make eval-host` (saved extractions and saved answers are in the repo, so the rerun needs no API key).

**Go-to-market.** Third-party risk, KYC/AML and compliance analysts, who must defend each sentence to a reviewer. See `GTM.md`.

**Open source.** SelfGraph PR hydra-db/selfgraph#1574 (closes #1496): a wrong figure passed `check_citations` and `check_answerable`. Fixed in both SDKs.

- Code: https://github.com/vaibhav4046/provenant
- Site: https://provenant-theta.vercel.app
- Launch reel (38 s): https://github.com/vaibhav4046/provenant/raw/main/docs/media/provenant_launch.mp4
- Demo film (73 s): https://github.com/vaibhav4046/provenant/blob/main/docs/media/provenant_demo.mp4
