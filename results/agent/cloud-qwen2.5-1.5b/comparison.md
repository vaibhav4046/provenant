Model: Qwen2.5-1.5B-Instruct, Q4_K_M GGUF, llama.cpp server. Machine: cloud container: Linux x86_64, 4 CPU cores (Xeon 2.3 GHz), no GPU. Run date: 2026-12-28.
Questions: 100 from test_2356 (stratified sample, seed 42), the same for every system.

| Metric | Current pipeline (HydraDB graph) | Control: pgvector, no agent | LangGraph agent (pgvector) |
|---|---|---|---|
| official | 0.52 | 0.51 | 0.54 |
| em | 0.49 | 0.47 | 0.46 |
| hits@4 | 0.7978 | 0.6404 | 0.573 |
| hits@10 | 0.8202 | 0.6966 | 0.6404 |
| abstention_f1 | 0.3158 | 0.2222 | 0.3529 |
| answered | 92 | 93 | 94 |
| citation_integrity | 0.4891 | 0.4301 | 0.3936 |
| errors | 0 | 0 | 0 |
| llm_calls_per_question | 0.99 | 1 | 3.38 |
| prompt_tokens_per_question | 3509.5 | 3332.1 | 6013.4 |
| latency_p50_s | 28.4 | 22.3 | 44.9 |
| latency_p95_s | 45.9 | 39.1 | 71.9 |
| tokens_per_1000_questions | 3640700 | 3435600 | 6245600 |
| vm_usd_per_1000_questions | 1.82 | 1.44 | 2.83 |
| official: comparison_query | 0.4412 | 0.3824 | 0.3824 |
| official: inference_query | 0.7812 | 0.9062 | 0.9062 |
| official: null_query | 0.2727 | 0.1818 | 0.2727 |
| official: temporal_query | 0.3913 | 0.3043 | 0.3913 |

Dumb baselines, one fixed answer for every question (official score): 'Yes' 0.32, 'No' 0.2, 'Insufficient information.' 0.11.

- Agent minus Current pipeline (HydraDB graph): +2.0 points (95% CI -6.0 to +10.0). Agent worse on 7 questions, better on 9.
- Agent minus Control: pgvector, no agent: +3.0 points (95% CI -2.0 to +9.0). Agent worse on 3 questions, better on 6.

Framework overhead (STUB model and index, 100 runs): LangGraph 3.6 ms, plain Python 1.18 ms, difference 2.42 ms for one question.
