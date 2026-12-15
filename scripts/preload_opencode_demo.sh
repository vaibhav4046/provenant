#!/usr/bin/env bash
# Pre-load four real analyst turns into a dedicated OpenCode session for the Loom walkthrough.
# NEVER pass --continue: it overrides --session and injects into the active coding session.
set -euo pipefail

OC="${OPENCODE_BIN:-/c/Users/lalwa/.kiro/crew/engines/opencode-v1/opencode.exe}"
SID="ses_provenant_demo_01"
DIR="$(cd "$(dirname "$0")/.." && pwd)"

run_turn() {
  local title="$1"
  local prompt="$2"
  "$OC" run --dir "$DIR" --session "$SID" --title "$title" --auto "$prompt"
}

run_turn "Provenant demo - source check" \
  "Connect to Provenant and check which risk databases, sanctions lists, and company policy rules are active right now."

run_turn "Provenant demo - sanctions hold" \
  "Screen our three priority counterparties from the sanctions check against Provenant's OpenSanctions graph. Show exact matching lists and hold any confirmed hits for approval."

run_turn "Provenant demo - multi-hop vs vector RAG" \
  "Run a multi-hop diligence check from our strongest verified MultiHop-RAG failure trace where Vector RAG failed and Provenant succeeded. Show the exact HydraDB path, publication dates, [n] citations, and compare side-by-side against Vector RAG."

run_turn "Provenant demo - unrecorded fact trap" \
  "What sentence did Sam Bankman-Fried receive according to our verified local records, and is there any verified link to an unlinked entity? If the records do not prove it, stop and tell me."

echo "Session ready: $SID"
echo "Open it in OpenCode with: opencode run --session $SID"
echo "Live follow-up to paste: Check pending approval tickets and verify the audit chain."
