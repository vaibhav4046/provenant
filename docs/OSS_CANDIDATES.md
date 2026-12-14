# Upstream contribution candidates

These are friction points hit while building Provenant. Each one is reproducible and small.
**Nothing has been filed or opened upstream.** That needs the maintainer's/user's approval.

## HydraDB (github.com/hydra-db/hydradb)

### 1. Usage reporting is on by default and the node binds all interfaces (docs + defaults)

- **Observed:** a fresh `graph-node` tried to POST usage reports to `telemetry.hydradb.com`. It also listened on
  `0.0.0.0` for Bolt, HTTP and admin.
- **Workaround here:** `GRAPH_USAGE_REPORT_ENABLED=false`, `GRAPH_QUERY_TELEMETRY_ENABLED=false`, and loopback
  `GRAPH_*_ADDR`.
- **Candidate PR:** a README "Privacy & network" section that lists both flags, and a commented-out block in the
  example compose file. Separately, discuss defaulting the admin listener to loopback.

### 2. LAGraph install script depends on a release tarball URL

- **Observed:** the tarball download returned HTTP 403 in a network-restricted build environment. A `git clone` of
  the same tag (`v1.0.2`) worked.
- **Candidate PR:** fall back to `git clone --branch <tag>` when the tarball fetch fails. Also document
  `LAGRAPH_LIB_DIR` for linking a prebuilt static LAGraph.

### 3. Cypher subset: document the constraints in one place

Constraints hit while writing queries:

- one relationship type per pattern
- `RETURN` limited to `binding.property` or aggregates
- no untyped or undirected patterns

The error messages were clear, but a single "supported OpenCypher subset" table would save trial and error.

## SelfGraph (github.com/hydra-db/selfgraph)

### 4. README on `main` documents APIs that are not in the PyPI release

- **Observed:** the GitHub docs describe options such as `cypher_timeout` and store classes that SelfGraph 0.3.0
  (PyPI) rejects or does not ship. Main is 0.3.1.dev0.
- **Candidate PR:** add a "since vX.Y" note to new options, or a compatibility table in the README.

### 5. `Readiness.counts` is a dict, and the docs read as if there were `ready()` / `lint()` helpers

- **Observed:** the actual API is `readiness()`, returning `counts` (a dict) and `lint`.
- **Candidate PR:** a docstring and README example that shows the returned shape.

### 6. `retrieve("")` raises instead of returning an empty result

- **Observed:** an empty query reaches the seed search and errors. Provenant guards this for all three systems
  (`systems.empty_question_answer`).
- **Candidate PR:** return an empty `RetrievalResult` for blank queries, with a test.

### 7. `entity_id()` strips organisation suffixes, including "Holdings"

This is intended behaviour, but surprising. "Megacorp Holdings" and "Megacorp" collapse to one id. Worth one line in
the docs next to the resolver description.
