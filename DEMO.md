# DEMO: Phase 5 in 3 minutes

If you cannot run it live, play [`docs/media/phase5_demo.mp4`](docs/media/phase5_demo.mp4) (39 s).

You need `uv`, Docker and a Bash shell (Git Bash on Windows). No LLM, no GPU and no API key. Do steps 0 and 1 once before the demo, because the first run downloads packages and the dataset.

## 0. Before the demo (once)

```bash
bash scripts/phase5_demo.sh
```

This starts PostgreSQL with pgvector and installs the locked packages. It gets the public dataset. It runs the new tests, the evaluation gate, the negative control and the score checks.

## 1. The gate passes (0:00 to 0:30)

```bash
export PROVENANT_PG_DSN=postgresql://provenant:provenant@127.0.0.1:5536/provenant
uv run --no-sync python scripts/eval_gate.py
```

Say: "CI replays answers that a local model wrote. Retrieval, the agent graph and scoring run for real." Point at `GATE PASS`.

## 2. The gate fails on purpose (0:30 to 1:00)

```bash
uv run --no-sync python scripts/eval_gate.py --negative-control
```

Say: "This drops the three best search hits." Point at the `REGRESSION` lines, `GATE FAIL` and exit code 1.

## 3. The agent numbers (1:00 to 1:30)

```bash
cat results/agent/cloud-qwen2.5-1.5b/comparison.md
```

Say that the ranking is not settled, and say where the agent is worse. Say the number of questions and the model. A 1.5B model on a CPU is small.

## 4. The reranker (1:30 to 2:00)

```bash
cat results/rerank/report.json
uv run --no-sync python -m pytest -q tests/test_reranker.py
```

Say: "This compares the fine-tuned model with BM25 and the public model. Training did not see these questions." Then say the honest limit: the articles are shared, so read the unseen-evidence row.

## 5. Your own notes (2:00 to 3:00)

This step needs the local model server (the command is in `scripts/agent_eval.sh`) and `bash scripts/setup_ml.sh`. Start both before the demo.

```bash
printf 'How much is the monthly rent?\nWhat is the WiFi password?\n' > .local/q.txt
uv run --no-sync python scripts/brief.py --notes examples/notes_sim/notes --questions .local/q.txt --out .local/brief.md
cat .local/brief.md
```

Say: "The notes are simulated. An answer with a citation names its file. An answer without one says so. The second question has no answer in the notes." Then show the scorecard:

```bash
cat results/SCORECARD.md
```

Stop the database: `docker stop pv-postgres`.
