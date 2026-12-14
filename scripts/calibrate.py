"""Choose Provenant's knobs on splits/dev_200.json ONLY, with zero LLM calls, then freeze them.

What is tuned (all structural, none touch question wording):
  * retrieval: strategy (bfs|ppr), depth, context order        -> maximise mean(Hits@4, article recall)
  * abstention: which check_answerable verdicts abstain, how question terms are formed, and the check's depth
                                                               -> maximise (correct abstentions - wrong abstentions)
Gold evidence/answers are read here only to SCORE candidate configs on dev, exactly as the evaluator does.
Output: configs/provenant.json (+ artifacts/calibration_report.json with every candidate's dev score).

Depth 3 is not in the grid: in the MultiHop-RAG graph every entity is 2 hops from its Article and 3 from its
Publisher, so 3-hop reads cover most of the graph and exceed HydraDB's 30 s per-query limit.
SelfGraph's per-question work is CPU-bound Python, so the HydraDB reads run in --workers processes.
"""

from __future__ import annotations

import argparse
import asyncio
import itertools
import json
import os
import shutil
import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from provenant.config import get_settings, seed_everything  # noqa: E402
from provenant.dataset import load_corpus, load_gold, load_split  # noqa: E402
from provenant.evaluator import retrieval_scores  # noqa: E402
from provenant.generator import Generator, fit_budget  # noqa: E402
from provenant.graph_store import open_graph  # noqa: E402
from provenant.llm import LLMClient  # noqa: E402
from provenant.retriever import ProvenantConfig, ProvenantSystem, config_path, question_terms  # noqa: E402
from provenant.systems import ContextItem  # noqa: E402

STRATEGIES = ("bfs", "ppr")
DEPTHS = (1, 2)
ANSWERABLE_DEPTHS = (1,)  # depth 2 gave the same verdicts in a smoke run at twice the cost
TERM_MODES = ("ner", "auto")
ABSTAIN_POLICIES: list[tuple[str, ...]] = [
    (),
    ("not_answerable",),
    ("not_answerable", "uncertain"),
    ("not_answerable", "partial"),
    ("not_answerable", "partial", "uncertain"),
]

# A task is ("retrieve", strategy, depth, qid, query) or ("answerable", terms_mode, depth, qid, query).
Task = tuple[str, str, int, str, str]


def _ckpt_dir() -> Path:
    return get_settings().artifacts_dir / "calibration_ckpt"


def load_checkpoints() -> dict[Task, Any]:
    """Results already computed by earlier (possibly interrupted) runs; one JSON line per finished read."""
    done: dict[Task, Any] = {}
    for f in sorted(_ckpt_dir().glob("*.jsonl")):
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:  # a line cut short by a crash
                continue
            done[tuple(row["task"])] = row["result"]  # type: ignore[index]
    return done


async def _run_tasks(tasks: list[Task]) -> list[tuple[Task, Any]]:
    """Worker body: one graph connection, tasks in order; a failed HydraDB read is recorded, not raised.

    Each result is appended to this worker's checkpoint file as soon as it exists, so an interrupted run resumes.
    """
    seed_everything()
    out: list[tuple[Task, Any]] = []
    _ckpt_dir().mkdir(parents=True, exist_ok=True)
    ckpt = (_ckpt_dir() / f"{os.getpid()}.jsonl").open("a", encoding="utf-8")
    async with open_graph() as graph:
        gen = Generator(LLMClient(get_settings()))  # never called: retrieval only
        systems: dict[tuple[str, int], ProvenantSystem] = {}
        for task in tasks:
            kind, a, depth, _qid, query = task
            try:
                if kind == "retrieve":
                    key = (a, depth)
                    if key not in systems:
                        cfg = ProvenantConfig(strategy=a, depth=depth, order="selfgraph")  # type: ignore[arg-type]
                        systems[key] = ProvenantSystem(graph, gen, cfg)
                    items, _ = await systems[key].retrieve_items(query)
                    out.append((task, [it.model_dump() for it in items]))
                else:
                    terms = question_terms(query) if a == "ner" else None
                    rep = await graph.check_answerable(query, terms=terms, depth=depth)
                    out.append((task, rep.verdict))
            except Exception as exc:  # noqa: BLE001 - e.g. a HydraDB query timeout; scored as a miss / no verdict
                out.append((task, {"error": f"{type(exc).__name__}: {str(exc)[:200]}"}))
            ckpt.write(json.dumps({"task": list(task), "result": out[-1][1]}) + "\n")
            ckpt.flush()
    ckpt.close()
    return out


def _worker(tasks: list[Task]) -> list[tuple[Task, Any]]:
    return asyncio.run(_run_tasks(tasks))


def run_parallel(tasks: list[Task], workers: int) -> dict[Task, Any]:
    results: dict[Task, Any] = {t: r for t, r in load_checkpoints().items() if t in set(tasks)}
    todo = [t for t in tasks if t not in results]
    print(f"  {len(results)} reads restored from checkpoints, {len(todo)} to run", flush=True)
    shards = [todo[i::workers] for i in range(workers)]
    with ProcessPoolExecutor(max_workers=workers) as pool:
        for part in pool.map(_worker, [s for s in shards if s]):
            results.update(part)
    return results


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--workers", type=int, default=max(1, min(4, os.cpu_count() or 1)))
    ap.add_argument("--fresh", action="store_true", help="discard checkpoints (after re-ingesting or code changes)")
    args = ap.parse_args()
    if args.fresh:
        shutil.rmtree(_ckpt_dir(), ignore_errors=True)
    seed_everything()
    s = get_settings()
    dev = load_split("dev_200", load_gold())
    if args.limit:
        dev = dev[: args.limit]
    url_of = {a.doc_id: a.url for a in load_corpus()}
    answerable = [g for g in dev if g.evidence]
    report: dict[str, Any] = {"split": "dev_200", "n": len(dev), "workers": args.workers, "retrieval": []}
    report["abstention"] = []

    tasks: list[Task] = [
        ("retrieve", st, d, g.qid, g.query) for st, d in itertools.product(STRATEGIES, DEPTHS) for g in answerable
    ]
    tasks += [
        ("answerable", tm, d, g.qid, g.query) for tm, d in itertools.product(TERM_MODES, ANSWERABLE_DEPTHS) for g in dev
    ]
    t0 = time.perf_counter()
    print(
        f"calibrating on {len(dev)} dev questions: {len(tasks)} HydraDB reads in {args.workers} processes", flush=True
    )
    results = run_parallel(tasks, args.workers)
    report["seconds"] = round(time.perf_counter() - t0, 1)
    report["errors"] = sum(isinstance(v, dict) for v in results.values())

    best_r, best_cfg = -1.0, ProvenantConfig()
    for strategy, depth in itertools.product(STRATEGIES, DEPTHS):
        fetched = []
        for g in answerable:
            got = results[("retrieve", strategy, depth, g.qid, g.query)]
            fetched.append([] if isinstance(got, dict) else [ContextItem.model_validate(x) for x in got])
        errors = sum(isinstance(results[("retrieve", strategy, depth, g.qid, g.query)], dict) for g in answerable)
        for order in ("selfgraph", "passages_first"):
            hits, rec = [], []
            for g, items in zip(answerable, fetched, strict=True):
                if order == "passages_first":
                    items = sorted(items, key=lambda it: (it.kind != "passage", it.n))
                items = fit_budget(items)
                passages = [i.text for i in items if i.kind == "passage"]
                hits.append(retrieval_scores(passages, [e.fact for e in g.evidence])["hits@4"])
                gold_urls = {e.url for e in g.evidence}
                got_urls = {url_of.get(i.doc_id or "", "") for i in items}
                rec.append(len(gold_urls & got_urls) / len(gold_urls))
            score = (sum(hits) / len(hits) + sum(rec) / len(rec)) / 2
            row = {
                "strategy": strategy,
                "depth": depth,
                "order": order,
                "hits@4": round(sum(hits) / len(hits), 4),
                "article_recall": round(sum(rec) / len(rec), 4),
                "score": round(score, 4),
                "read_errors": errors,
            }
            report["retrieval"].append(row)
            print(row, flush=True)
            if score > best_r:
                best_r = score
                best_cfg = ProvenantConfig(strategy=strategy, depth=depth, order=order)  # type: ignore[arg-type]

    best_a, best_pol, best_terms, best_depth = -(10**9), ("not_answerable",), "ner", ANSWERABLE_DEPTHS[0]
    for terms_mode, depth in itertools.product(TERM_MODES, ANSWERABLE_DEPTHS):
        verdicts = []
        for g in dev:
            v = results[("answerable", terms_mode, depth, g.qid, g.query)]
            verdicts.append(("error" if isinstance(v, dict) else v, g.question_type == "null_query"))
        for pol in ABSTAIN_POLICIES:
            tp = sum(v in pol and null for v, null in verdicts)
            fp = sum(v in pol and not null for v, null in verdicts)
            fn = sum(v not in pol and null for v, null in verdicts)
            net = tp - fp
            report["abstention"].append(
                {
                    "terms": terms_mode,
                    "depth": depth,
                    "abstain_on": list(pol),
                    "tp": tp,
                    "fp": fp,
                    "fn": fn,
                    "net": net,
                    "errors": sum(v == "error" for v, _ in verdicts),
                }
            )
            print(report["abstention"][-1], flush=True)
            if net > best_a:
                best_a, best_pol, best_terms, best_depth = net, pol, terms_mode, depth

    final = best_cfg.model_copy(
        update={
            "abstain_verdicts": best_pol,
            "question_terms": best_terms,
            "answerable_depth": best_depth,
            "calibrated_on": f"dev_200 n={len(dev)} at {datetime.now(UTC).date().isoformat()}; "
            f"retrieval score {best_r:.4f}; abstention net {best_a}",
        }
    )
    out = config_path()
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(final.model_dump_json(indent=2), encoding="utf-8")
    report["chosen"] = final.model_dump()
    (s.artifacts_dir / "calibration_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(f"chosen -> {out}: {final.model_dump()} ({report['seconds']} s, {report['errors']} read errors)")
    return 0


if __name__ == "__main__":
    sys.exit(main())
