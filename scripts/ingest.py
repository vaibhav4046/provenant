"""Chronological ingestion: cached extraction -> HydraDB (via SelfGraph) + FAISS index for the baselines.

make ingest-mini                 # 25 oldest articles into namespace provenant-mini
make ingest                      # all 609 articles
python scripts/ingest.py --estimate              # exact token counts + USD projection, spends $0
python scripts/ingest.py --mode spacy            # $0 deterministic extraction instead of the LLM
python scripts/ingest.py --fresh-extract         # ignore the cache, extract again (costs money in llm mode)
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from provenant.baselines.index import VectorIndex, make_chunks  # noqa: E402
from provenant.config import get_settings, seed_everything  # noqa: E402
from provenant.cost_tracker import BudgetExceededError, resolve_price  # noqa: E402
from provenant.dataset import load_corpus  # noqa: E402
from provenant.extraction import (  # noqa: E402
    ExtractionCache,
    LLMExtractor,
    SpacyExtractor,
    estimate_llm_extraction_tokens,
    extract_all,
)
from provenant.graph_store import (
    build_name_index,  # noqa: E402
    open_graph,  # noqa: E402
)
from provenant.ingestion import load_graph  # noqa: E402
from provenant.llm import Embedder, LLMClient  # noqa: E402
from provenant.tokens import count_tokens  # noqa: E402


def projection(articles, mode: str) -> dict:  # type: ignore[no-untyped-def]
    s = get_settings()
    out: dict = {"articles": len(articles)}
    if mode == "llm":
        price = resolve_price(s.litellm_model, s.price_input_per_mtok, s.price_output_per_mtok)
        pt = estimate_llm_extraction_tokens(articles)["prompt_tokens"]
        typical_out, worst_out = 700 * len(articles), s.extraction_max_tokens * len(articles)
        out["extraction"] = {
            "model": s.litellm_model,
            "prompt_tokens": pt,
            "usd_typical": round(price.cost(pt, typical_out), 4),
            "usd_worst_case": round(price.cost(pt, worst_out), 4),
        }
    if not s.embedding_model.startswith("local:"):
        et = sum(count_tokens(c.text) for c in make_chunks(articles))
        ep = resolve_price(s.embedding_model, s.price_embed_per_mtok, 0.0)
        out["embeddings"] = {"model": s.embedding_model, "tokens": et, "usd": round(ep.cost(et, 0), 4)}
    out["budget_usd"] = s.max_usd_budget
    return out


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--limit", type=int, default=None, help="only the N oldest articles")
    ap.add_argument("--namespace", default=None)
    ap.add_argument("--mode", choices=["llm", "spacy"], default=None)
    ap.add_argument("--fresh-extract", action="store_true")
    ap.add_argument("--estimate", action="store_true")
    ap.add_argument("--skip-graph", action="store_true")
    ap.add_argument("--skip-faiss", action="store_true")
    ap.add_argument("--skip-readiness", action="store_true", help="no graph health report at the end (slow on 4 cores)")
    ap.add_argument(
        "--name-index-only", action="store_true", help="only (re)build the HydraDB name-word index of the namespace"
    )
    args = ap.parse_args()
    seed_everything()
    s = get_settings()
    mode = args.mode or s.extraction_mode
    namespace = args.namespace or s.hydradb_namespace
    articles = load_corpus()
    if args.limit:
        articles = articles[: args.limit]
    proj = projection(articles, mode)
    print("projection:", json.dumps(proj, indent=1))
    if args.estimate:
        return 0
    if args.name_index_only:
        async with open_graph(namespace) as graph:
            t1 = time.perf_counter()
            stats = await build_name_index(graph)
        print("name index:", stats | {"seconds": round(time.perf_counter() - t1, 1)})
        return 0

    client = LLMClient(s)
    cache_path = s.artifacts_dir / "extractions.jsonl"
    if args.fresh_extract and cache_path.exists():
        cache_path.rename(cache_path.with_suffix(f".jsonl.bak-{int(time.time())}"))
    cache = ExtractionCache(cache_path, s.artifacts_dir / "dlq.jsonl")
    extractor = LLMExtractor(client) if mode == "llm" else SpacyExtractor()
    t0 = time.perf_counter()
    try:
        records, stats = await extract_all(articles, extractor, cache, concurrency=s.extraction_concurrency)
    except BudgetExceededError as exc:
        print(f"ABORTED by spend circuit breaker: {exc}", file=sys.stderr)
        return 2
    report: dict = {
        "namespace": namespace,
        "mode": mode,
        "extractor": extractor.name,
        "extractor_hash": extractor.fingerprint(),
        "extraction": stats,
        "extraction_seconds": round(time.perf_counter() - t0, 1),
        # one-time ingestion cost = what the cached extractions originally cost (rerun cost is $0)
        "extraction_usd_one_time": round(sum(r.usd for r in records.values()), 6),
        "extraction_tokens_one_time": {
            "prompt": sum(r.prompt_tokens for r in records.values()),
            "completion": sum(r.completion_tokens for r in records.values()),
        },
    }
    print("extraction:", stats)

    if not args.skip_graph:
        async with open_graph(namespace) as graph:
            report["graph_load"] = await load_graph(
                graph, articles, records, cache, manifest_path=s.artifacts_dir / f"manifest_{namespace}.json"
            )
            t1 = time.perf_counter()
            report["name_index"] = await build_name_index(graph) | {"seconds": round(time.perf_counter() - t1, 1)}
            print("name index:", report["name_index"])
            if not args.skip_readiness:
                rd = await graph.readiness()
                report["readiness"] = {
                    "ready": rd.ready,
                    "counts": rd.counts,
                    "lint": [dict(x) if not isinstance(x, dict) else x for x in rd.lint],
                }
        counts = report.get("readiness", {}).get("counts", "not measured")
        print("graph:", json.dumps(report["graph_load"]), json.dumps(counts)[:400])

    if not args.skip_faiss and not args.limit:
        t1 = time.perf_counter()
        try:
            idx = await VectorIndex.build(articles, Embedder(s, client.tracker), s.artifacts_dir)
        except BudgetExceededError as exc:
            print(f"ABORTED by spend circuit breaker: {exc}", file=sys.stderr)
            return 2
        report["faiss"] = {"chunks": len(idx.chunks), "seconds": round(time.perf_counter() - t1, 1)}

    report["ledger"] = client.tracker.snapshot()
    out = s.artifacts_dir / f"ingest_report_{namespace}.json"
    out.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(f"report -> {out}")
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
