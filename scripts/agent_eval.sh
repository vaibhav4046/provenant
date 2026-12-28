#!/usr/bin/env bash
# The full agent comparison with a real local model. No API key. It takes hours on 4 CPU cores.
# Needs: Linux, uv, Docker, and about 5 GB of disk.
#   bash scripts/agent_eval.sh                      # writes results/agent/my-run/
#   RUN=name SAMPLE=20 bash scripts/agent_eval.sh   # a smaller run in another folder
#   MODEL_SIZE=7b RUN=big SAMPLE=40 bash scripts/agent_eval.sh   # the larger model
# A run that stops can be started again: answered questions are not asked again.
set -euo pipefail
cd "$(dirname "$0")/.."

RUN="${RUN:-my-run}"
SAMPLE="${SAMPLE:-100}"
SEED=42
SPLIT=test_2356 # the frozen split; the pipeline settings were chosen on dev_200
# MODEL_SIZE=7b uses a larger model: about 5 GB of files, 10 GB of memory and several times the run time.
MODEL_SIZE="${MODEL_SIZE:-1.5b}"
case "$MODEL_SIZE" in
  1.5b)
    REPO=https://huggingface.co/Qwen/Qwen2.5-1.5B-Instruct-GGUF/resolve/91cad51170dc346986eccefdc2dd33a9da36ead9
    FILES=(qwen2.5-1.5b-instruct-q4_k_m.gguf)
    SHAS=(6a1a2eb6d15622bf3c96857206351ba97e1af16c30d7a74ee38970e434e9407e)
    NAME=qwen2.5-1.5b-instruct MEMORY=6g LABEL="Qwen2.5-1.5B-Instruct" ;;
  7b)
    REPO=https://huggingface.co/Qwen/Qwen2.5-7B-Instruct-GGUF/resolve/bb5d59e06d9551d752d08b292a50eb208b07ab1f
    FILES=(qwen2.5-7b-instruct-q4_k_m-00001-of-00002.gguf qwen2.5-7b-instruct-q4_k_m-00002-of-00002.gguf)
    SHAS=(dfce12e3862a5283ccfb88221b48480e58745165de856439950d0f22590580db
          539cf93f78e887edea1c04e2d7d8cdaca9d01dae9c9025bcb8accbe29df3d72a)
    NAME=qwen2.5-7b-instruct MEMORY=10g LABEL="Qwen2.5-7B-Instruct" ;;
  *) echo "MODEL_SIZE must be 1.5b or 7b" >&2; exit 2 ;;
esac
SERVER=ghcr.io/ggml-org/llama.cpp@sha256:997afcc08f53e946733e60c3677171103c47cd0d588b68375f30eca3978a5647
MODELS="${MODELS:-$PWD/.local/models}"
OUT="results/agent/$RUN"

export LLM_PROVIDER=openai LLM_MODEL="$NAME" LLM_API_BASE=http://127.0.0.1:8080/v1
export OPENAI_API_KEY=local-server-no-key PRICE_INPUT_PER_MTOK=0 PRICE_OUTPUT_PER_MTOK=0 LLM_TIMEOUT_S=1800
export EMBEDDING_MODEL=local:BAAI/bge-small-en-v1.5 EXTRACTION_MODE=spacy
export PROVENANT_PG_DSN=postgresql://provenant:provenant@127.0.0.1:5536/provenant
export RUN_MACHINE="${RUN_MACHINE:-$(uname -sm), $(nproc) CPU cores, no GPU}"

mkdir -p "$MODELS" "$OUT"
for i in "${!FILES[@]}"; do
  [ -f "$MODELS/${FILES[$i]}" ] || curl -fL --retry 3 -o "$MODELS/${FILES[$i]}" "$REPO/${FILES[$i]}"
  echo "${SHAS[$i]}  $MODELS/${FILES[$i]}" | sha256sum -c -
done

bash scripts/setup_ml.sh
uv run --no-sync python scripts/download_dataset.py > /dev/null

bash scripts/setup_hydradb_dirs.sh docker
docker compose up -d
bash scripts/wait_ready.sh
docker ps --format '{{.Names}}' | grep -qx pv-postgres || docker run -d --name pv-postgres --memory 1g \
  -p 127.0.0.1:5536:5432 -e POSTGRES_USER=provenant -e POSTGRES_PASSWORD=provenant -e POSTGRES_DB=provenant \
  pgvector/pgvector:pg16
for _ in $(seq 60); do docker exec pv-postgres pg_isready -q -h 127.0.0.1 -U provenant && break; sleep 1; done
docker rm -f pv-llm > /dev/null 2>&1 || true # a server from an earlier run may hold another model
docker run -d --name pv-llm --memory "$MEMORY" -p 127.0.0.1:8080:8080 -v "$MODELS":/models:ro "$SERVER" \
  -m "/models/${FILES[0]}" --host 0.0.0.0 --port 8080 -c 8192 -np 1 -t 4 --cache-ram 0 --alias "$NAME"
for _ in $(seq 120); do curl -sf http://127.0.0.1:8080/health > /dev/null && break; sleep 2; done

# The current pipeline reads the graph. The agent and the control read pgvector.
[ -f artifacts/ingest_report_provenant.json ] || uv run --no-sync python scripts/ingest.py --mode spacy --skip-faiss --skip-readiness
uv run --no-sync python scripts/pg_load.py --out "$OUT/pgvector.json"

[ -f "$OUT/run.json" ] || cat > "$OUT/run.json" <<JSON
{
  "model": "$LABEL, Q4_K_M GGUF, llama.cpp server",
  "model_sha256": "${SHAS[*]}",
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
