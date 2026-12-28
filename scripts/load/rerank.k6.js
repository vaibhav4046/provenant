// Load test of the reranker service on THIS machine. No database, no paid model.
//   uv run --extra rerank uvicorn provenant.rerank.service:app --port 8340     # terminal 1
//   k6 run scripts/load/rerank.k6.js                                           # terminal 2
// Each request asks the cross-encoder to order 10 passages of 100 words for one question.
import http from "k6/http";
import { check } from "k6";

const BASE = __ENV.BASE_URL || "http://127.0.0.1:8340";
if (!/^http:\/\/(127\.0\.0\.1|localhost)(:\d+)?$/.test(BASE)) throw new Error("local servers only");

const filler =
  "The company said on Tuesday that the board had met twice before the announcement and that regulators were told. ";
const passages = Array.from({ length: 10 }, (_, i) =>
  i === 7 ? `Acme bought Globex in March. ${filler.repeat(5)}` : `Report number ${i} about shipping. ${filler.repeat(5)}`,
);
const body = JSON.stringify({ query: "Who bought Globex?", passages, top_k: 3 });

export const options = {
  vus: Number(__ENV.VUS || 4),
  duration: __ENV.DURATION || "60s",
  summaryTrendStats: ["avg", "med", "p(95)", "p(99)", "max"],
  thresholds: { http_req_failed: ["rate<0.01"], checks: ["rate>0.999"] },
};

export function setup() {
  console.log(`request body: ${body.length} bytes`);
}

export default function () {
  const res = http.post(`${BASE}/rerank`, body, { headers: { "content-type": "application/json" } });
  check(res, { "right passage is first": (r) => r.status === 200 && r.json("results.0.index") === 7 });
}
