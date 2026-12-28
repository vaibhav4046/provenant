#!/usr/bin/env bash
# One command for the Phase 5 checks. Needs uv, Docker and network access to fetch the public dataset.
# No LLM, no GPU, no API key: the gate replays recorded local-model answers.
#   bash scripts/phase5_demo.sh
set -euo pipefail
cd "$(dirname "$0")/.."
export UV_PYTHON="${UV_PYTHON:-3.12}"
export PROVENANT_PG_DSN="${PROVENANT_PG_DSN:-postgresql://provenant:provenant@127.0.0.1:5536/provenant}"

if ! docker ps --format '{{.Names}}' | grep -qx pv-postgres; then
  docker run -d --rm --name pv-postgres --memory 1g -p 127.0.0.1:5536:5432 \
    -e POSTGRES_USER=provenant -e POSTGRES_PASSWORD=provenant -e POSTGRES_DB=provenant pgvector/pgvector:pg16
fi
# -h 127.0.0.1: the image restarts once during setup, and only the final server listens on TCP.
for _ in $(seq 60); do docker exec pv-postgres pg_isready -q -h 127.0.0.1 -U provenant && break; sleep 1; done

uv sync --frozen --extra dev --extra agent --extra screen
uv run --no-sync python scripts/download_dataset.py > /dev/null
uv run --no-sync pytest -q tests/test_agent.py tests/test_prompts.py tests/test_eval_gate.py tests/test_reranker.py tests/test_notes.py tests/test_sanctions.py

echo "== Evaluation gate (must pass) =="
uv run --no-sync python scripts/eval_gate.py
echo "== Negative control: broken retriever (must fail) =="
bash scripts/gate_negative.sh
echo "== Scores: recompute the committed numbers from the committed answers =="
for check in agent_compare failure_analysis consistency notes_eval scorecard; do
  uv run --no-sync python "scripts/$check.py" --check
done
uv run --no-sync python scripts/model_compare.py --check
echo "== Scorecard =="
cat results/SCORECARD.md
echo "OK. Stop the database with: docker stop pv-postgres"
