# PROOF: each claim and how to check it

Written in ASD-STE100 Simplified Technical English. A number counts only if a committed command prints it.
The scores are in [`results/SCORECARD.md`](results/SCORECARD.md), which `python scripts/scorecard.py` writes.

## The product: sanctions check

| Claim | Evidence | Check it |
|---|---|---|
| It screens the official UK and US lists | `src/provenant/sanctions/lists.py` | `python -m provenant.sanctions fetch` |
| Accuracy and false alarms on real data, against two baselines | `results/screening/report.md` | `python scripts/screen_eval.py --check` |
| One command starts it | `deploy/screening/compose.yml`, CI job `screening` | `docker compose -f deploy/screening/compose.yml up --build` |
| Web page passes WCAG checks on each state | `web/scripts/axe-screening.mjs`, CI job `screening` | CI log |
| A renamed ship is found by its number | `tests/test_sanctions.py` | `pytest tests/test_sanctions.py` |
| The record shows changes | `provenant.audit`, `tests/test_sanctions.py` | `python -m provenant.sanctions verify` |
| Timestamp of the newest record | `service.anchor` (OpenTimestamps) | `python -m provenant.sanctions anchor` |

An AI review with no earlier context then broke the first version. It found missed short names and titles. It found NO MATCH for unchecked input, unsafe file reading and a weak log check. Each has a test in `tests/test_sanctions.py`.

Not shown: no real business has used it yet. No false-alarm measure on people's names. No legal review.

## Scope

| Requirement | Evidence | Check it |
|---|---|---|
| LangGraph agent against the current pipeline: same questions, model and scorer; worse results reported | `src/provenant/agent.py`, `results/agent/cloud-qwen2.5-1.5b/comparison.md`, `failures.md` | `python scripts/agent_compare.py --check` |
| The comparison cannot be incomplete or mixed | `load_runs` stops on a missing question or two configurations | `scripts/agent_compare.py` |
| pgvector retrieval | `src/provenant/pgindex.py`, `results/agent/cloud-qwen2.5-1.5b/pgvector.json` | `python scripts/pg_load.py` |
| Versioned prompts | `src/provenant/prompts/`, `lock.json` | `pytest tests/test_prompts.py` |
| Evaluation gate in CI, 40 golden cases, diff of changed cases | `scripts/eval_gate.py`, `gate/` | `python scripts/eval_gate.py` |
| The gate fails on a regression | CI step "The gate must fail on an injected retrieval bug" | `bash scripts/gate_negative.sh` |
| Tracing | `src/provenant/tracing.py` (OpenTelemetry, local JSON lines) | `pytest tests/test_agent.py -k spans` |
| Azure Container Apps as code, validated only | `infra/azure/`, CI job `terraform` | `terraform -chdir=infra/azure validate` |
| Monthly cost with source and read date | `infra/azure/cost.md` | `python infra/azure/cost.py` |
| PyTorch reranker on CPU, MLflow, held-out test, simple baseline | `scripts/train_reranker.py`, `results/rerank/report.json` | `python scripts/train_reranker.py` |
| FastAPI service and drift check | `src/provenant/rerank/` | `pytest tests/test_reranker.py` |
| Accessibility of the web screens | `web/scripts/axe.mjs`, CI job `web` | `cd web && npm run axe` |
| Docker Compose and Kubernetes | `docker-compose.yml`, `deploy/k8s/`, CI job `image` | CI log of the job `image` |
| Data pipeline with tests (dbt, DuckDB) | `data_pipeline/`, `results/pipeline/report.md` | `bash data_pipeline/run.sh --check` |
| Retrieval against a keyword baseline, p95 latency, cost | `results/retrieval/report.json` | `python scripts/retrieval_eval.py` |
| Structured output with a schema check | `scripts/schema_eval.py`, `schema.json` in the run folder | `python scripts/schema_eval.py --check` |
| A second, larger model on 40 of the same questions | `results/agent/cloud-qwen2.5-7b/`, `model_compare.json` | `python scripts/model_compare.py --check` |
| Traces and scores in a self-hosted Langfuse (879 scores sent and read back) | `scripts/langfuse_up.sh`, `scripts/langfuse_export.py`, `docs/media/langfuse_traces.png` | `python scripts/langfuse_export.py` |
| Consistency of answers | `scripts/consistency.py`, `consistency.json` | `python scripts/consistency.py --check` |
| Report over your own notes, resumable | `scripts/brief.py`, `tests/test_notes.py` | `pytest tests/test_notes.py` |

## Reproduction of the earlier laptop run

The earlier run was on the owner's laptop. This work ran in a cloud container. These values agree:

| Value | Laptop | Cloud container |
|---|---|---|
| Text chunks | 3365 (`results/agent/pgvector.json`) | 3365 (`results/agent/cloud-qwen2.5-1.5b/pgvector.json`) |
| Graph entities and name tokens | 21,576 and 52,956 (README) | 21,576 and 52,956 (`results/graph_load/hydradb-0.5.0.txt`) |
| Graph retrieval against the committed baseline | `results/perf/baseline.json` | `pytest tests/test_graph_store_perf.py -k live` passed (needs a loaded HydraDB; CI skips it) |

`results/agent/pgvector.json` is the laptop file. It was not changed. No model answer of the laptop run was in
the repository, so no laptop model number is reported here.

## What was wrong at the start, and is fixed

| Found | Fix |
|---|---|
| CI was red: a guard test rejected the SQL of `pgindex.py` | SQL built with `psycopg.sql` identifiers. The test did not change. |
| The gate had no recorded answers, so it could not run | Recorded 40 cases with a named local model |
| The negative control passed also when the script crashed | It now needs exit code 1 and a lower retrieval metric |
| The cost estimate left out the load balancer and two public IP addresses | Added. The total changed from 18.63 to 44.18 USD a month. |
| The comparison script could score an incomplete run | It stops |
| No comparison and no reranker report were committed | Run and committed |
| `latest` HydraDB image loaded the corpus very slowly | Pinned to 0.5.0. Logs: `results/graph_load/`. |
| A second AI review found: notes could reach a hosted model through `LLM_LANES` | The guard checks every model address |
| The same review found: "correct" was shown only with a lenient rule | Lenient and strict scores are both shown |
| The same review found: the gate did not check temperature or token limit | It fails when they differ from the recording |

## Second review, by an AI agent with no earlier context

It worked through `docs/REVIEW_CHECKLIST.md` from a fresh clone. It is not a human review. It found these, and they are fixed:

| Found | Fix |
|---|---|
| The use-case page and website cards showed numbers and quotes from a run that could see the gold answers | Rewritten from the blind runs. `python scripts/check_product_claims.py` runs in CI. |
| "Stops for a person in 8 to 9 of 10" was an AI judge's grade, and the false alarms were left out: HALT on 38 and 37 of 50 safe requests. | The README, posts and website labels say both |
| The README left out that plain Opus and Fable beat Provenant on 18 analyst tasks | Stated |
| With a proxy set, note text could go to the proxy | Local addresses bypass the proxy. A test with a fake proxy covers it. |
| A broken embedding model passed the gate, because the gate replays stored vectors | CI now runs the real embedding model on a sample |
| Failure classes counted a retrieved article as enough, also when the needed sentence was missing | The class now tests the sentence |
| The notes test was simulated and too small to test retrieval | Removed, with its numbers |

The older videos that showed the judge's grade as halts were removed. The website card clips were not made again.

## Not done

- No cloud deployment and no live link. The rules of this work do not allow it.
- No cloud trace or evaluation service (it needs a login). Langfuse runs on your own machine only. No model as judge.
- No GPU. The 7B run has 40 questions and unclean timings. No claim about models that were not run.
- The work has no human reviewer. Two AI agents reviewed it. Neither ran the language models.
- The evaluation gate does not cover the current graph pipeline, the keyword search or the reranker.
