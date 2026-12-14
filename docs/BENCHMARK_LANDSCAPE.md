# Benchmark landscape for risk, finance and legal RAG

Research date: 14 December 2026. Written in ASD-STE100 Simplified Technical English.

**What our graph holds** (`docs/USE_CASES.md`, `docs/PREMORTEM.md`): 609 news articles dated 26 Sep to 25 Dec 2023, and 74,541 OpenSanctions entities. It holds no filings, no contracts and no data-room documents. Building the graph from 609 articles took about 38 minutes.

**How to read the verdicts.** "Yes" means we can run it on the existing graph with no new corpus. "No" means it needs a corpus we do not have, or it does not test retrieval over our graph. Each fact comes from a page I opened. "Not on page" means the page I opened did not state it.

## Summary

| Benchmark | Verdict (under 3 hours on our graph) |
|---|---|
| MultiHop-RAG | **Yes.** Same news-RAG setting. Use a query sample. |
| OpenSanctions Pairs | **Partly.** Runs on its own pairs. It tests a matcher, not our graph. |
| Sanctions alert disposition (arXiv 2611.28914) | **No.** Tests an LLM, and needs new synthetic data. |
| FinanceBench | **No.** Needs SEC filings. |
| FinQA, ConvFinQA | **No.** Tables in company reports. |
| FinTextQA | **No.** Needs a finance textbook corpus. |
| FinDER | **No.** Needs large filing collections. |
| BizBench | **No.** Code and table reasoning, no retrieval. |
| LegalBench | **No.** Legal reasoning tasks, no corpus. |
| HotpotQA, MuSiQue, 2WikiMultiHopQA | **No.** Wikipedia corpus. A small separate graph is possible but slow. |
| AMLBench | **No.** Blockchain transfers, 5.05 million records. |

## Benchmarks

### MultiHop-RAG
- **URL:** https://github.com/yixuantt/MultiHop-RAG, paper https://arxiv.org/abs/2401.15391 (27 Jan 2024, COLM 2024)
- **Tests:** retrieval and reasoning over 2 to 4 news documents per query. Queries also use document metadata.
- **Size:** 2,556 queries. Hugging Face lists the size class as 1,000 to 10,000 rows.
- **Licence:** ODC-BY (GitHub page and Hugging Face).
- **Needs documents we lack:** no. The knowledge base is an English news corpus. Our graph holds 609 articles. The repo page did not state the article count, so confirm that our 609 equal the benchmark corpus before you claim a score.
- **Verdict: yes.** Run a sample of 200 to 300 queries. Cost depends on how many LLM calls each query needs. State the sample size in the result.

### OpenSanctions Pairs
- **URL:** https://arxiv.org/abs/2603.11051 (24 Feb 2026, revised 25 Aug 2026)
- **Tests:** pairwise entity matching on sanctions and OSINT records. It covers Latin, Cyrillic and Arabic scripts. The paper reports a rule-based matcher at 91.3% F1 and GPT-4o at 99.0% F1.
- **Size:** about 755,500 expert-labelled pairs, about 1 million entities, 293 source datasets.
- **Licence:** the page lists CC BY 4.0 for the article. It states no separate dataset licence.
- **Needs documents we lack:** it needs the pairs file. Our graph holds OpenSanctions entities, but the benchmark does not query a graph.
- **Verdict: partly.** A matcher test on a pair sample fits in 3 hours. It would test our name matching, not our retrieval. Provenant calls no LLM, so only the rule-based path applies.

### Sanctions alert disposition (Huyut)
- **URL:** https://arxiv.org/abs/2611.28914 (21 Nov 2026)
- **Tests:** whether open LLMs can clear level-1 sanctions alerts using a written policy. Focus: Turkish name variants.
- **Size:** 7,103 listed persons, 12,200 synthetic customers, 7,383 alerts.
- **Licence:** paper under the arXiv licence. The data licence is not on the page. Code and outputs are said to be on GitHub.
- **Verdict: no.** It tests an LLM. It needs the synthetic customers. We would have to rebuild the sanctions list match.

### FinanceBench
- **URL:** https://arxiv.org/abs/2311.11944 (20 Nov 2023), https://github.com/patronus-ai/financebench
- **Tests:** open-book questions on public company filings. The paper reports GPT-4-Turbo with retrieval failed or refused 81% of a 150-case sample.
- **Size:** 10,231 questions in the full set (on request from the authors). 150 are open.
- **Licence:** CC BY-NC-ND 4.0 (arXiv page and Hugging Face). The GitHub page shows no licence.
- **Needs documents we lack:** yes. The repo ships the filing PDFs (10-K, 10-Q, 8-K types).
- **Verdict: no.** Long filings are a new corpus. Ingest time for 150 filings would exceed the 38 minutes we used for 609 short articles. Non-commercial licence also limits use in a product claim.

### FinQA and ConvFinQA
- **URLs:** https://github.com/czyssrs/FinQA (EMNLP 2021), https://github.com/czyssrs/ConvFinQA (EMNLP 2022)
- **Tests:** multi-step numerical reasoning over text plus tables from company reports. ConvFinQA turns each into a multi-turn chat.
- **Size:** ConvFinQA 3,892 conversations and 14,115 questions. FinQA size: not on page.
- **Licence:** MIT (both).
- **Verdict: no.** The context is supplied per question. The test measures arithmetic reasoning, not retrieval over our graph.

### FinTextQA
- **URL:** https://arxiv.org/abs/2405.09980 (16 May 2024)
- **Tests:** long-form finance question answering with source attribution.
- **Size:** 1,262 QA pairs from finance textbooks and government agency websites.
- **Licence:** not on page.
- **Verdict: no.** It needs the textbook and agency corpus.

### FinDER
- **URL:** https://arxiv.org/abs/2504.15800 (22 Apr 2025, v3 3 Sep 2025)
- **Tests:** retrieval over large finance document collections using short, informal expert queries.
- **Size:** 5,703 query, evidence and answer triplets.
- **Licence:** not on page.
- **Verdict: no.** The task is to search large filing collections. We hold none.

### BizBench
- **URL:** https://arxiv.org/abs/2311.06602 (11 Nov 2023)
- **Tests:** eight quantitative reasoning tasks for business and finance, mostly program synthesis over financial data.
- **Size and licence:** not on page.
- **Verdict: no.** It does not test retrieval over a graph.

### LegalBench
- **URL:** https://github.com/HazyResearch/legalbench
- **Tests:** 162 legal reasoning tasks (for example hearsay classification).
- **Licence:** each task follows its own licence.
- **Verdict: no.** There is no retrieval step. It measures the model, not our evidence layer.

### HotpotQA, MuSiQue, 2WikiMultiHopQA
- **URLs:** https://hotpotqa.github.io/, https://arxiv.org/abs/2108.00573 (MuSiQue, TACL 2022), https://arxiv.org/abs/2011.01060 (2Wiki, COLING 2020)
- **Test:** multi-hop questions over Wikipedia paragraphs. MuSiQue uses 2 to 4 hops and about 25,000 questions. 2Wiki gives each question a reasoning path. HotpotQA asks for supporting facts.
- **Size:** MuSiQue about 25,000. HotpotQA and 2Wiki: not on the pages I opened.
- **Licence:** HotpotQA CC BY-SA 4.0. MuSiQue and 2Wiki: dataset licence not on page.
- **Verdict: no.** The corpus is Wikipedia, not news or sanctions. A separate graph for 200 questions is possible. It is a different test from our use case, and graph build time is the risk.

### AMLBench
- **URL:** https://arxiv.org/abs/2611.02530 (2 Nov 2026)
- **Tests:** whether LLM agents can trace illicit fund flows on Ethereum from limited clues.
- **Size:** 24 real cases, about 5.05 million transfer records. Licence: CC BY 4.0 (arXiv page).
- **Verdict: no.** It needs transfer data and fund-tracing tools. We hold neither.

## Related result (a study, not a benchmark)
- **Federal Reserve Board, FEDS 2025-092** (Sep 2025): LLMs cut sanctions-screening false positives by 92% and raised detection by 11% against the best fuzzy baseline. It is a preliminary staff paper. https://www.federalreserve.gov/econres/feds/files/2025092pap.pdf

## Not verified
- IBM AML and SAML-D transaction datasets, Bretton AI "L1 AML Bench", and a Castellum.AI 500-case benchmark appeared only in search snippets. I did not open them, so I give no figures.
- I found no single public benchmark that covers sanctions, PEP and adverse-media screening together.

## What this means for a claim
- The only benchmark we can run honestly in under 3 hours is MultiHop-RAG on a sample. Say "sample of N queries".
- A sanctions test needs the OpenSanctions Pairs file. It would test name matching only.
- Do not cite a finance or legal score for Provenant. We have not run those tests, and the corpora do not match.
