#!/usr/bin/env bash
# Prepare .hydradb/ for the HydraDB node: a store directory and a 0600 auth token.
# The container runs as uid 10001; on Linux/WSL bind mounts must be owned by that uid.
# Docker Desktop (macOS/Windows) maps ownership itself, so the chown is skipped there.
set -euo pipefail
cd "$(dirname "$0")/.."
mode="${1:-docker}"   # docker | binary
mkdir -p .hydradb/store .hydradb/cache
if [ ! -s .hydradb/auth-token ]; then
  # 32 random bytes, hex encoded. Never committed (.gitignore covers .hydradb/).
  python3 -c 'import secrets; print(secrets.token_hex(32))' > .hydradb/auth-token
fi
chmod 600 .hydradb/auth-token
if [ "$mode" = "docker" ] && [ "$(uname -s)" = "Linux" ] && ! docker info 2>/dev/null | grep -qi 'docker desktop'; then
  if [ "$(stat -c %u .hydradb/store)" != "10001" ]; then
    if [ "$(id -u)" = "0" ]; then chown -R 10001:10001 .hydradb/store .hydradb/auth-token
    else sudo chown -R 10001:10001 .hydradb/store .hydradb/auth-token; fi
  fi
fi
echo "hydradb dirs ready (mode=$mode)"
