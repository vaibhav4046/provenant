# PROOF: each claim and how to check it

Written in ASD-STE100 Simplified Technical English. A number counts only if a committed command prints it.
The scores are in [`results/SCORECARD.md`](results/SCORECARD.md), which `python scripts/scorecard.py` writes.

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
| Consistency of answers | `scripts/consistency.py`, `consistency.json` | `python scripts/consistency.py --check` |
| Report over your own notes, resumable | `scripts/brief.py`, `tests/test_notes.py`, `results/notes/` | `python scripts/notes_eval.py --check` |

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

## Not done

- No cloud deployment and no live link. The rules of this work do not allow it.
- No hosted trace or evaluation service (it needs a login). No model as judge.
- No larger model and no GPU. No claim about quality with another model.
- No screen recording of the new parts. `DEMO.md` is the script for one.
- The work has no human reviewer. A second AI agent read the diff once. It did not run the models or the gate.
- The evaluation gate does not cover the current graph pipeline, the keyword search or the reranker.
