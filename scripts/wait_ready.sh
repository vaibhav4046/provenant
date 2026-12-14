#!/usr/bin/env bash
# Poll HydraDB's admin readiness endpoint until it answers 200, or fail after ~90s.
set -euo pipefail
url="${HYDRADB_HEALTH_URL:-http://127.0.0.1:9090/readyz}"
for _ in $(seq 1 90); do
  if curl -fsS --max-time 2 "$url" >/dev/null 2>&1; then echo "HydraDB READY ($url)"; exit 0; fi
  sleep 1
done
echo "HydraDB not ready after 90s ($url)" >&2; exit 1
