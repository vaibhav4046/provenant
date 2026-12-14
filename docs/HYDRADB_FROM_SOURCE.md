# Running open-source HydraDB from source

`make up` prefers the official image `ghcr.io/hydra-db/hydradb:latest`. In the environment where Provenant was
built, the container registry's blob host was unreachable, so the node was built from source. The steps below are
equivalent to the ones that were run (versions are exact; adjust the cmake flags for your platform).

## Versions used

| Component | Version |
|---|---|
| HydraDB | 0.5.0, commit `0deffbc91d262b34048e55af75ed08c80fab4449` |
| Rust | 1.99.0 |
| LAGraph | v1.0.2 (git tag), static library |
| SelfGraph | 0.3.0 from PyPI (pinned in `pyproject.toml`) |

## Build

```bash
# 1. LAGraph (static). Clone the tag instead of downloading the release tarball (see OSS_CANDIDATES.md).
git clone --depth 1 --branch v1.0.2 https://github.com/GraphBLAS/LAGraph /tmp/lagraph
cmake -S /tmp/lagraph -B /tmp/lagraph/build -DBUILD_SHARED_LIBS=OFF -DCMAKE_INSTALL_PREFIX=/opt/lagraph
cmake --build /tmp/lagraph/build -j && cmake --install /tmp/lagraph/build

# 2. HydraDB node, with the same feature set as the Docker image
git clone https://github.com/hydra-db/hydradb && cd hydradb
LAGRAPH_LIB_DIR=/opt/lagraph/lib cargo build --release -p graph-node \
  --features server-runtime,indexer-runtime,experimental-cypher-engine,datafusion-cypher-engine
install target/release/graph-node /usr/local/bin/graph-node
```

## Run (what `scripts/hydradb_native.sh start` does)

- Binds Bolt, HTTP and admin to **127.0.0.1**. The defaults listen on all interfaces.
- Sets `GRAPH_USAGE_REPORT_ENABLED=false` and `GRAPH_QUERY_TELEMETRY_ENABLED=false`. Usage reporting is on by
  default and posts to an external host.
- Sets `RUST_MIN_STACK=33554432`, the same value the official compose file uses.
- Uses an auth token from `.hydradb/auth-token` (random, mode 0600, created by `scripts/setup_hydradb_dirs.sh`).
- Readiness: `GET http://127.0.0.1:9090/readyz`. `scripts/wait_ready.sh` polls it for up to 90 s.

Then run `make probe`. It runs 13 contract checks:

- Bolt auth
- typed edge writes and reads
- `IN $list` filters
- `algo.SSpaths`
- SelfGraph insert, retrieve, supersede and `as_of`
- `check_answerable` and `check_citations`
- readiness

It writes `artifacts/probe_report.json` and exits non-zero on any failure.
