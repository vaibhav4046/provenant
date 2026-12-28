#!/usr/bin/env bash
# The gate must reject a broken retriever for the right reason: exit code 1 AND a lower retrieval metric.
# A crash (exit code 2, a stack trace, no database) is not a pass.
set -u
cd "$(dirname "$0")/.."
out="$(uv run --no-sync python scripts/eval_gate.py --negative-control 2>&1)"
code=$?
echo "$out"
if [ "$code" -ne 1 ] || ! grep -q '^REGRESSION pgvector_rag: hits@' <<<"$out"; then
  echo "ERROR: the gate did not reject the broken retriever (exit code $code)"
  exit 1
fi
echo "OK: the gate rejected the broken retriever"
