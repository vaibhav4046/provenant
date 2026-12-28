#!/usr/bin/env bash
# The full agent comparison with a real local model. No API key. It takes hours on 4 CPU cores.
# Needs: Linux, uv, Docker, and about 5 GB of disk.
#   bash scripts/agent_eval.sh                      # writes results/agent/my-run/
#   RUN=name SAMPLE=20 bash scripts/agent_eval.sh   # a smaller run in another folder
# A run that stops can be started again: answered questions are not asked again.
set -euo pipefail
cd "$(dirname "$0")/.."

RUN="${RUN:-my-run}"
SAMPLE="${SAMPLE:-100}"
SEED=42
SPLIT=test_2356 # the frozen split; the pipeline settings were chosen on dev_200
MODEL=qwen2.5-1.5b-instruct-q4_k_m.gguf
MODEL_SHA=6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e
MODEL_URL="https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9/$MODEL"
SERVER=ghcr.io/ggml-org/llama.cpp@sha256:997afcc08f53e946733e60c3677171103c47cd0d588b68375f30eca3978a5647
MODELS="${MODELS:-$PWD/.local/models}"
OUT="results/agent/$RUN"

export LLM_PROVIDER=openai LLM_MODEL=qwen2.5-1.5b-instruct LLM_API_BASE=http://127.0.0.1:8080/v1
export OPENAI_API_KEY=local-server-no-key PRICE_INPUT_PER_MTOK=0 PRICE_OUTPUT_PER_MTOK=0 LLM_TIMEOUT_S=1800
export EMBEDDING_MODEL=local:BAAI/bge-small-en-v1.5 EXTRACTION_MODE=spacy
export PROVENANT_PG_DSN=postgresql://provenant:provenant@127.0.0.1:5536/provenant
export RUN_MACHINE="${RUN_MACHINE:-$(uname -sm), $(nproc) CPU cores, no GPU}"

mkdir -p "$MODELS" "$OUT"
[ -f "$MODELS/$MODEL" ] || curl -fL --retry 3 -o "$MODELS/$MODEL" "$MODEL_URL"
echo "$MODEL_SHA  $MODELS/$MODEL" | sha256sum -c -

bash scripts/setup_ml.sh
uv run --no-sync python scripts/download_dataset.py > /dev/null

bash scripts/setup_hydradb_dirs.sh docker
docker compose up -d
bash scripts/wait_ready.sh
docker ps --format '{{.Names}}' | grep -qx pv-postgres || docker run -d --name pv-postgres --memory 1g \
  -p 127.0.0.1:5536:5432 -e POSTGRES_USER=provenant -e POSTGRES_PASSWORD=provenant -e POSTGRES_DB=provenant \
  pgvector/pgvector:pg16
for _ in $(seq 60); do docker exec pv-postgres pg_isready -q -h 127.0.0.1 -U provenant && break; sleep 1; done
docker ps --format '{{.Names}}' | grep -qx pv-llm || docker run -d --name pv-llm --memory 6g \
  -p 127.0.0.1:8080:8080 -v "$MODELS":/models:ro "$SERVER" \
  -m "/models/$MODEL" --host 0.0.0.0 --port 8080 -c 8192 -np 1 -t 4 --cache-ram 0 --alias qwen2.5-1.5b-instruct
for _ in $(seq 120); do curl -sf http://127.0.0.1:8080/health > /dev/null && break; sleep 2; done

# The current pipeline reads the graph. The agent and the control read pgvector.
[ -f artifacts/ingest_report_provenant.json ] || uv run --no-sync python scripts/ingest.py --mode spacy --skip-faiss --skip-readiness
uv run --no-sync python scripts/pg_load.py --out "$OUT/pgvector.json"

[ -f "$OUT/run.json" ] || cat > "$OUT/run.json" <<JSON
{
  "model": "Qwen2.5-1.5B-Instruct, Q4_K_M GGUF, llama.cpp server",
  "model_sha256": "$MODEL_SHA",
  "server_image": "$SERVER",
  "machine": "$RUN_MACHINE",
  "date": "$(date -u +%F)",
  "split": "$SPLIT",
  "sample": $SAMPLE,
  "seed": $SEED
}
JSON
# One request at a time, so a latency is not a wait in a queue. All systems answer one question before the next.
RESULTS_DIR="$OUT" uv run --no-sync python scripts/run_eval.py --split "$SPLIT" --sample "$SAMPLE" --seed "$SEED" \
  --systems provenant_hydradb,pgvector_rag,langgraph_agent --concurrency 1
uv run --no-sync python scripts/agent_compare.py --dir "$OUT"
uv run --no-sync python scripts/failure_analysis.py --dir "$OUT"
