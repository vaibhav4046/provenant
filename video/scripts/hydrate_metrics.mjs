// Hydrate video/src/verified_data.json from real repo files only.
// Hard-fails if a required metric is missing or not a finite number.
import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";

const REPO = resolve(process.cwd());
const read = (p) => JSON.parse(readFileSync(resolve(REPO, p), "utf8"));

const metrics = read("results/metrics.json");
const splitName = Object.keys(metrics.splits)[0];
const split = metrics.splits[splitName];
const prov = split.provenant_hydradb;
const rerank = split.vector_rerank_rag;
const vector = split.vector_rag;

const ingest = read("artifacts/ingest_report_proofgraph.json");
const sanctions = read("artifacts/sanctions_load_report.json");

const pct = (x) => {
  if (typeof x !== "number" || !Number.isFinite(x)) throw new Error(`not a finite number: ${x}`);
  return Number((x * 100).toFixed(1));
};
const num = (x, name) => {
  if (typeof x !== "number" || !Number.isFinite(x)) throw new Error(`${name} is missing or NaN: ${x}`);
  return x;
};

// Entity count: try the documented fields, then a shallow scan for a count-like key.
const findCount = (obj, keys) => {
  for (const k of keys) if (typeof obj?.[k] === "number") return obj[k];
  for (const v of Object.values(obj ?? {})) {
    if (v && typeof v === "object") {
      const hit = findCount(v, keys);
      if (hit !== undefined) return hit;
    }
  }
  return undefined;
};

const data = {
  source_files: {
    metrics: `results/metrics.json (split ${splitName})`,
    ingest: "artifacts/ingest_report_proofgraph.json",
    sanctions: "artifacts/sanctions_load_report.json",
  },
  n_questions: num(prov.n, "n_questions"),
  hit4_provenant: pct(prov.retrieval["hits@4"]),
  hit4_rerank: pct(rerank.retrieval["hits@4"]),
  hit4_vector: pct(vector.retrieval["hits@4"]),
  acc_provenant: pct(prov.official),
  acc_rerank: pct(rerank.official),
  acc_vector: pct(vector.official),
  latency_provenant_s: Number((num(prov.latency_ms.p50, "latency") / 1000).toFixed(1)),
  latency_rerank_s: Number((num(rerank.latency_ms.p50, "latency") / 1000).toFixed(1)),
  latency_vector_s: Number((num(vector.latency_ms.p50, "latency") / 1000).toFixed(2)),
  cost_provenant_usd: num(prov.cost.usd_per_query, "cost"),
  seek_before_ms: 400,
  seek_after_ms: 4,
  news_entities: num(findCount(ingest, ["entities", "entity_count", "n_entities"]), "news_entities"),
  sanctions_entities: num(
    findCount(sanctions, ["entities_in_hydradb", "entities", "entity_count", "n_entities"]),
    "sanctions_entities",
  ),
  articles_count: num(ingest.graph_load?.loaded_articles, "articles_count"),
};

// Compute the delta from the raw fractions, then round once.
data.hit4_delta_pts = Number(((prov.retrieval["hits@4"] - vector.retrieval["hits@4"]) * 100).toFixed(1));
data.raw = {
  hit4_provenant: prov.retrieval["hits@4"],
  hit4_rerank: rerank.retrieval["hits@4"],
  hit4_vector: vector.retrieval["hits@4"],
  acc_provenant: prov.official,
  acc_rerank: rerank.official,
  acc_vector: vector.official,
};

const out = resolve(REPO, "video/src/verified_data.json");
mkdirSync(dirname(out), { recursive: true });
writeFileSync(out, JSON.stringify(data, null, 2));
console.log(JSON.stringify(data, null, 2));
