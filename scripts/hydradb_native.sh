#!/usr/bin/env bash
# Run a source-built HydraDB `graph-node` (no Docker) with the same ports/env as docker-compose.yml.
# Build: see docs/HYDRADB_FROM_SOURCE.md. Usage: scripts/hydradb_native.sh start|stop
set -euo pipefail
cd "$(dirname "$0")/.."
pidfile=.hydradb/graph-node.pid
case "${1:-start}" in
  start)
    command -v graph-node >/dev/null || { echo "graph-node not on PATH" >&2; exit 1; }
    if [ -f "$pidfile" ] && kill -0 "$(cat "$pidfile")" 2>/dev/null; then echo "already running"; exit 0; fi
    export RUST_MIN_STACK=33554432 CLOUD_PROVIDER=local LOCAL_PATH="$PWD/.hydradb/store" \
      GRAPH_NAMESPACE=default GRAPH_ID=default GRAPH_CELL_ID=cell-0 GRAPH_CELLS=cell-0 GRAPH_NODE_ID=node-0 \
      GRAPH_BOLT_NODE_ADDRESSES=node-0=127.0.0.1:7687 GRAPH_ADVERTISED_BOLT_ADDR=127.0.0.1:7687 \
      GRAPH_DATA_CACHE_DIR="$PWD/.hydradb/cache" GRAPH_AUTH_TOKEN_FILE="$PWD/.hydradb/auth-token" \
      GRAPH_ALLOW_PLAINTEXT=true GRAPH_BOLT_ADDR=127.0.0.1:7687 GRAPH_HTTP_ADDR=127.0.0.1:8443 \
      GRAPH_ADMIN_ADDR=127.0.0.1:9090 GRAPH_USAGE_REPORT_ENABLED=false GRAPH_QUERY_TELEMETRY_ENABLED=false \
      GRAPH_SLOW_QUERY_MS="${GRAPH_SLOW_QUERY_MS:-2000}"
    nohup graph-node > .hydradb/graph-node.log 2>&1 &
    echo $! > "$pidfile"; echo "graph-node started (pid $(cat "$pidfile"))" ;;
  stop)
    if [ -f "$pidfile" ]; then kill "$(cat "$pidfile")" 2>/dev/null || true; rm -f "$pidfile"; fi
    echo "graph-node stopped" ;;
esac
