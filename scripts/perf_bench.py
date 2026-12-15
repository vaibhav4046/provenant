"""Retrieval latency benchmark: the evidence path of provenant_hydradb, no LLM call.

Runs, for a fixed stratified sample of dev questions, the same steps `ProvenantSystem.answer` runs before it
calls the generator (NER terms, check_answerable, retrieve_items, fit_budget) plus the graph trace the harness
adds. It records the ordered evidence (ids and texts) as the golden output, wall time, and the Bolt queries
(count, busy time, wall time with at least one query in flight, per query shape).

  python scripts/perf_bench.py --out results/perf/baseline.json                  # one at a time, cold process
  python scripts/perf_bench.py --out results/perf/after.json --warm-pass         # also a second, warm pass
  python scripts/perf_bench.py --out results/perf/par8.json --parallel 8

Read-only: it never writes to HydraDB. Switch optimisations off with the PROVENANT_PERF_* variables (see
results/perf/REPORT.md); run with all of them set to 0 for the baseline.
"""

from __future__ import annotations

import argparse
import asyncio
import contextvars
import json
import os
import platform
import re
import statistics
import sys
import time
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from run_eval import stratified_sample  # noqa: E402

from provenant.dataset import load_gold, load_split  # noqa: E402
from provenant.generator import fit_budget  # noqa: E402
from provenant.graph_store import open_graph  # noqa: E402
from provenant.retriever import ProvenantSystem, question_terms  # noqa: E402

_QID: contextvars.ContextVar[str] = contextvars.ContextVar("perf_qid", default="-")
_LOG: list[tuple[str, str, float, float]] = []  # (qid, shape, start, end)
_WRITE = re.compile(r"\b(CREATE|MERGE|SET|DELETE|REMOVE|DETACH)\b", re.I)


def _shape(query: str) -> str:
    q = " ".join(query.split())
    return q[:110]


def install_probe() -> None:
    """Count and time every Bolt statement, per question (contextvar), without changing what is sent."""
    from selfgraph import HydraDBStore

    orig = HydraDBStore._exec

    async def probe(self: Any, query: str, params: Any = None) -> Any:
        if _WRITE.search(query):
            raise RuntimeError(f"perf_bench is read-only, refusing to run: {query[:80]}")
        t0 = time.perf_counter()
        try:
            return await orig(self, query, params)
        finally:
            _LOG.append((_QID.get(), _shape(query), t0, time.perf_counter()))

    HydraDBStore._exec = probe  # type: ignore[method-assign]


def union_seconds(spans: list[tuple[float, float]]) -> float:
    total, cur_s, cur_e = 0.0, None, None
    for s, e in sorted(spans):
        if cur_e is None or s > cur_e:
            if cur_e is not None:
                total += cur_e - cur_s  # type: ignore[operator]
            cur_s, cur_e = s, e
        else:
            cur_e = max(cur_e, e)
    if cur_e is not None:
        total += cur_e - cur_s  # type: ignore[operator]
    return total


async def one_question(system: ProvenantSystem, qid: str, query: str) -> dict[str, Any]:
    _QID.set(qid)
    cfg = system.config
    t0 = time.perf_counter()
    terms = question_terms(query) if cfg.question_terms == "ner" else None
    t_terms = time.perf_counter()
    rep = await system.check_answerable(query, terms=terms)
    t_ans = time.perf_counter()
    out: dict[str, Any] = {
        "qid": qid,
        "terms": terms,
        "verdict": rep.verdict,
        "missing": rep.missing,
        "connected": rep.connected,
        "hub_only": [list(h) if isinstance(h, list | tuple) else h for h in rep.hub_only],
        "answerable_terms": [t.term for t in rep.terms],
        "items": [],
        "seeds": [],
        "hubs": [],
        "trace": None,
    }
    t_ret = t_ans
    if rep.verdict not in cfg.abstain_verdicts:
        items, res = await system.retrieve_items(query)
        t_ret = time.perf_counter()
        out["seeds"] = [s.id for s in res.seeds]
        out["hubs"] = sorted(res.hubs)
        out["subgraph"] = [len(res.subgraph.entities), len(res.subgraph.relations)]
        out["items_all"] = [[it.n, it.kind, it.id, it.text, it.doc_id] for it in items]
        kept = fit_budget(items)
        out["items"] = [[it.n, it.kind, it.id, it.text, it.doc_id] for it in kept]
        trace = await system.graph_trace(res, limit=60)
        out["trace"] = trace
    t1 = time.perf_counter()
    out["wall_s"] = t1 - t0
    out["phase_s"] = {
        "ner": t_terms - t0,
        "check_answerable": t_ans - t_terms,
        "retrieve_items": t_ret - t_ans,
        "graph_trace": t1 - t_ret,
    }
    return out


def annotate_bolt(rows: list[dict[str, Any]]) -> None:
    for r in rows:
        mine = [(s, e) for q, _sh, s, e in _LOG if q == r["qid"]]
        r["bolt_queries"] = len(mine)
        r["bolt_busy_s"] = sum(e - s for s, e in mine)
        r["bolt_wall_s"] = union_seconds(mine)
        r["python_s"] = r["wall_s"] - r["bolt_wall_s"]
        shapes: dict[str, int] = {}
        for q, sh, _s, _e in _LOG:
            if q == r["qid"]:
                shapes[sh] = shapes.get(sh, 0) + 1
        r["bolt_shapes"] = shapes


def pct(xs: list[float], p: float) -> float:
    xs = sorted(xs)
    k = (len(xs) - 1) * p
    lo, hi = int(k), min(int(k) + 1, len(xs) - 1)
    return xs[lo] + (xs[hi] - xs[lo]) * (k - lo)


def summarise(rows: list[dict[str, Any]]) -> dict[str, Any]:
    w = [r["wall_s"] for r in rows]
    return {
        "n": len(rows),
        "median_s": statistics.median(w),
        "p95_s": pct(w, 0.95),
        "max_s": max(w),
        "mean_s": statistics.fmean(w),
        "bolt_queries_total": sum(r["bolt_queries"] for r in rows),
        "bolt_queries_median": statistics.median(r["bolt_queries"] for r in rows),
        "bolt_busy_s_total": sum(r["bolt_busy_s"] for r in rows),
        "python_s_median": statistics.median(r["python_s"] for r in rows),
    }


async def run_pass(system: ProvenantSystem, qs: list[Any], parallel: int) -> dict[str, Any]:
    _LOG.clear()
    t0 = time.perf_counter()
    if parallel <= 1:
        rows = [await one_question(system, g.qid, g.query) for g in qs]
    else:
        gate = asyncio.Semaphore(parallel)

        async def run(g: Any) -> dict[str, Any]:
            async with gate:
                return await one_question(system, g.qid, g.query)

        rows = list(await asyncio.gather(*(run(g) for g in qs)))
    total = time.perf_counter() - t0
    annotate_bolt(rows)
    return {"parallel": parallel, "total_wall_s": total, "summary": summarise(rows), "questions": rows}


async def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", required=True)
    ap.add_argument("--label", default="run")
    ap.add_argument("--n", type=int, default=20)
    ap.add_argument("--seed", type=int, default=7)
    ap.add_argument("--parallel", type=int, default=1)
    ap.add_argument("--warm-pass", action="store_true", help="run the same questions a second time in this process")
    args = ap.parse_args()

    gold = load_gold()
    qs = stratified_sample(load_split("dev_200", gold), args.n, args.seed)
    install_probe()
    boot = time.perf_counter()
    async with open_graph() as graph:
        t_open = time.perf_counter() - boot
        system = ProvenantSystem(graph, generator=None)  # type: ignore[arg-type]
        passes: dict[str, Any] = {}
        passes["cold"] = await run_pass(system, qs, args.parallel)
        if args.warm_pass:
            passes["warm"] = await run_pass(system, qs, args.parallel)
    doc = {
        "label": args.label,
        "python": platform.python_version(),
        "env": {k: v for k, v in os.environ.items() if k.startswith("PROVENANT_PERF")},
        "config": system.config.model_dump(),
        "namespace": graph.namespace,
        "questions": [g.qid for g in qs],
        "graph_open_s": t_open,
        "passes": passes,
    }
    out = Path(args.out)
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(doc, indent=1, default=str), encoding="utf-8")
    for name, p in passes.items():
        print(name, json.dumps(p["summary"]))


if __name__ == "__main__":
    asyncio.run(main())
