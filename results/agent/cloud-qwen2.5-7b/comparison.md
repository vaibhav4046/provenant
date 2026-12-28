Model: Qwen2.5-7B-Instruct, Q4_K_M GGUF, llama.cpp server. Machine: cloud container: Linux x86_64, 4 CPU cores (Xeon 2.3 GHz), no GPU. Run date: 2026-12-28.
Questions: 40 from test_2356 (stratified sample, seed 42), the same for every system.

| Metric | Current pipeline (HydraDB graph) | Control: pgvector, no agent | LangGraph agent (pgvector) |
|---|---|---|---|
| official | 0.575 | 0.575 | 0.625 |
| em | 0.575 | 0.575 | 0.6 |
| hits@4 | 0.8056 | 0.6111 | 0.6111 |
| hits@10 | 0.8056 | 0.6667 | 0.6667 |
| abstention_f1 | 0.2667 | 0.2857 | 0.3636 |
| answered | 29 | 30 | 33 |
| citation_integrity | 1.0 | 1.0 | 1.0 |
| errors | 0 | 0 | 0 |
| llm_calls_per_question | 1 | 1 | 2.35 |
| prompt_tokens_per_question | 3548.3 | 3343.0 | 4151.2 |
| latency_p50_s | 108.8 | 94.0 | 127.6 |
| latency_p95_s | 136.0 | 116.2 | 212.7 |
| tokens_per_1000_questions | 3601900 | 3394800 | 4250500 |
| vm_usd_per_1000_questions | 6.74 | 5.7 | 8.48 |
| official: comparison_query | 0.5714 | 0.4286 | 0.5714 |
| official: inference_query | 0.9231 | 0.9231 | 1.0 |
| official: null_query | 0.5 | 0.5 | 0.5 |
| official: temporal_query | 0.1111 | 0.3333 | 0.2222 |

Dumb baselines, one fixed answer for every question (official score): 'Yes' 0.25, 'No' 0.3, 'Insufficient information.' 0.1.

- Agent minus Current pipeline (HydraDB graph): +5.0 points (95% CI -7.5 to +17.5). Agent worse on 2 questions, better on 4.
- Agent minus Control: pgvector, no agent: +5.0 points (95% CI -5.0 to +15.0). Agent worse on 1 questions, better on 3.

Framework overhead (STUB model and index, 100 runs): LangGraph 3.59 ms, plain Python 1.19 ms, difference 2.4 ms for one question.
