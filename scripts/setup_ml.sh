#!/usr/bin/env bash
# Locked packages for the reranker and local embeddings, with the CPU build of torch.
# (The default Linux wheel of torch also pulls several GB of CUDA libraries.)
set -euo pipefail
cd "$(dirname "$0")/.."
export UV_PYTHON="${UV_PYTHON:-3.12}"
uv sync --frozen --extra dev --extra agent
uv pip install --python .venv/bin/python torch==2.15.0 --index-url https://download.pytorch.org/whl/cpu
uv export --frozen --extra dev --extra agent --extra ml --extra rerank --no-emit-project --no-hashes \
  | grep -vE '^(torch|nvidia-|cuda-|triton)' > .venv/requirements-cpu.txt
uv pip install --python .venv/bin/python -r .venv/requirements-cpu.txt
uv pip install --python .venv/bin/python \
  "en_core_web_sm @ https://github.com/explosion/spacy-models/releases/download/en_core_web_sm-3.8.0/en_core_web_sm-3.8.0-py3-none-any.whl"
