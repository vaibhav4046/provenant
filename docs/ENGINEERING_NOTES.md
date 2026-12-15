# Provenant engineering notes

Every number below comes from code in `src/provenant/` and measured files in `artifacts/` and `results/`.

## How Provenant uses HydraDB and SelfGraph

Provenant stores graph data in HydraDB over Bolt and builds and queries it through SelfGraph.

1. **Extract entities at zero LLM cost.** SpaCy `en_core_web_sm-3.8.0` extracts facts from 609 cached MultiHop-RAG articles (`$0`, `artifacts/ingest_report_proofgraph.json`).
2. **Build the temporal graph.** SelfGraph `insert` writes facts into namespace `proofgraph` with `contradiction="supersede"`.
3. **Track changed facts.** Newer facts mark older edges as `is_current=false` while keeping history readable for `as_of` queries.
4. **Report ingest warnings.** The `2,309.7 s` load built `21,576` entities, rejected `32` relations, and flagged `92` type violations.
5. **Index sanctions separately.** Namespace `sanctions` holds `74,541` OpenSanctions entities (`641,368` tokens), loaded in `49.8 s` (`1,496.8` entities/s, `artifacts/sanctions_load_report.json`).

## Question-time pipeline

- **Answerability check:** `check_answerable` (depth 3) confirms graph connectivity before any LLM call (`0` tokens on abstention).
- **Graph walk:** `retrieve` runs Personalized PageRank (depth 2, `20` seeds, hubs skipped) and numbers every evidence record.
- **Citation check:** `check_citations` checks every `[n]` reference in the draft against the retrieved evidence records.
- **Sanctions screen:** `provenant_screen_entity` scores entity names against `sanctions` and halts on matches `>= 0.85`.

## HydraDB speed optimizations

The adapter in `src/provenant/graph_store.py` (`SeekingHydraDBStore`) cuts Bolt overhead without changing returned rows.

- **Anchored per-ID seeks:** Rewrites `IN $list` queries (which HydraDB 0.5.0 scans as `~0.4 s`) into parallel equality seeks (`~4 ms`).
- **Edge-list cache:** Caches up to `200,000` complete entity edge lists in memory and clears them on any write Cypher.
- **Name-word seed index:** Maps stemmed entity tokens in `PGNameToken` (`200` entities max per word) instead of scanning every entity.
- **Emptiness probe:** Runs a 1-row label probe to skip unanchored edge scans on empty labels like `Profile`.
- **Connection pooling:** Uses `128` pooled Bolt connections and a `240 s` query timeout.
- **Synthetic scale test (`results/scale_test.json`):** On `10,000` synthetic vendors (`44,997` rows), 2-hop median latency took `9.81 ms` (`0` wrong results).

## Upstream SelfGraph contributions

We reported and submitted fixes for two verified `check_citations` bugs in `hydra-db/selfgraph`:

- **PR #1574 (closes `#1496`):** Keeps decimal and grouped figures (`5.3%`, `$2.1 billion`) whole in Python and TypeScript checks.
- **PR #1640 (closes `#1497`):** Splits unspaced CJK and Thai runs into record pieces and splits on `。`, `！`, and `？`.

## Known boundaries

- **Single-question latency:** A `20`-question retrieval probe took `25.3 s` median per question cold (`29.5 s` mean, `46.4 s` p95) and `2.4 s` warm. Raw runs: `results/perf/baseline.json` and `results/perf/after_fast.json`. The 500-question benchmark p50 is `117.0 s` (`results/metrics.json`).
- **SpaCy extraction ceiling:** Zero-cost spaCy NER extracts fewer relations than an LLM extractor, which limits graph density.
- **HydraDB 0.5.0 local writes:** Local writes hit upstream HydraDB `#318` on Windows, while reads and benchmarks run unaffected.
- **Demo sanctions licence:** Bundled OpenSanctions data carries a `CC BY-NC 4.0` non-commercial licence; paid deployments load OFAC SDN or licensed feeds.
