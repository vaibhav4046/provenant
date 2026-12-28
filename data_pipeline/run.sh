#!/usr/bin/env bash
# Build and test the warehouse in its own environment. Needs uv and data/ (scripts/download_dataset.py).
set -euo pipefail
cd "$(dirname "$0")"
[ -x .venv/bin/python ] || uv venv -q --python 3.12 .venv
uv pip install -q --python .venv/bin/python -r requirements.txt
.venv/bin/python report.py "$@"
