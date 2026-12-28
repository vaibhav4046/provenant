"""Retrieval alone, without a language model: a keyword baseline against vector, hybrid and reranked search.

    python scripts/retrieval_eval.py        # needs pgvector (scripts/pg_load.py) and the local models

Questions: the held-out test questions of scripts/train_reranker.py (no reranker training question is in them).
Latency is one query at a time and includes the query embedding. Cost uses the VM price in agent_compare.py.
"""

from __future__ import annotations

import asyncio
import json
import os
import platform
import statistics
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent_compare import VM_USD_PER_HOUR  # noqa: E402
from train_reranker import split_questions  # noqa: E402

from provenant.baselines.index import make_chunks  # noqa: E402
from provenant.config import ROOT, get_settings, seed_everything  # noqa: E402
from provenant.dataset import load_corpus  # noqa: E402
from provenant.evaluator import paired_bootstrap, percentile, retrieval_scores  # noqa: E402
from provenant.factory import PG_DSN_DEFAULT  # noqa: E402
from provenant.pgindex import PgVectorIndex  # noqa: E402
from provenant.rerank.bm25 import BM25  # noqa: E402
from provenant.rerank.model import CrossEncoderScorer  # noqa: E402

CANDIDATES = 20
RRF_K = 60  # the usual constant of reciprocal rank fusion
BASELINE = "bm25"
FINAL = "hybrid_rerank"
LABELS = {
    "bm25": "Keywords (BM25), the dumb baseline",
    "dense": "Vectors (pgvector)",
    "hybrid": "Hybrid (both, rank fusion)",
    "hybrid_rerank": "Hybrid, then the fine-tuned reranker",
}


def fuse(*rankings: list[str]) -> list[str]:
    """Reciprocal rank fusion: a chunk that is high in either list comes first. No scores are compared."""
    score: dict[str, float] = {}
    for ranking in rankings:
        for rank, chunk_id in enumerate(ranking, 1):
            score[chunk_id] = score.get(chunk_id, 0.0) + 1.0 / (RRF_K + rank)
    return sorted(score, key=lambda c: (-score[c], c))


def context_recall(passages: list[str], facts: list[str]) -> float:
    """Share of the gold evidence sentences that are in the passages."""
    squash = [p.replace(" ", "").replace("\n", "") for p in passages]
    gold = [f.replace(" ", "").replace("\n", "") for f in facts if f.strip()]
    return sum(any(g in p for p in squash) for g in gold) / len(gold) if gold else 0.0


async def main() -> int:
    from sentence_transformers import SentenceTransformer

    seed_everything()
    settings = get_settings()
    chunks = make_chunks(load_corpus())
    text = {c.chunk_id: c.text for c in chunks}
    ids = [c.chunk_id for c in chunks]
    bm25 = BM25([c.text for c in chunks])
    embedder = SentenceTransformer(settings.embedding_model.removeprefix("local:"))
    weights = settings.artifacts_dir / "reranker" / "model"
    if not weights.exists():
        raise SystemExit("no fine-tuned reranker: run python scripts/train_reranker.py first")
    scorer = CrossEncoderScorer(weights)
    index = PgVectorIndex(os.environ.get("PROVENANT_PG_DSN", PG_DSN_DEFAULT))
    if len(index.chunks()) != len(chunks):
        raise SystemExit("pgvector does not hold this corpus: run python scripts/pg_load.py first")
    _, test = split_questions(400, 150)

    rows: dict[str, list[dict[str, float]]] = {name: [] for name in LABELS}
    times: dict[str, list[float]] = {name: [] for name in LABELS}
    for i, g in enumerate(test, 1):
        t0 = time.perf_counter()
        keyword = [ids[j] for j in bm25.top(g.query, CANDIDATES)]
        t1 = time.perf_counter()
        vector = embedder.encode([g.query], normalize_embeddings=True, show_progress_bar=False)[0]
        dense = [c.chunk_id for c, _ in index.search(vector, CANDIDATES)]
        t2 = time.perf_counter()
        hybrid = fuse(keyword, dense)[:CANDIDATES]
        t3 = time.perf_counter()
        scores = scorer.score(g.query, [text[c] for c in hybrid])
        reranked = [hybrid[j] for j in sorted(range(len(hybrid)), key=lambda j: (-scores[j], j))]
        t4 = time.perf_counter()
        found = {"bm25": keyword, "dense": dense, "hybrid": hybrid, "hybrid_rerank": reranked}
        spent = {"bm25": t1 - t0, "dense": t2 - t1, "hybrid": t3 - t0, "hybrid_rerank": t4 - t0}
        facts = [e.fact for e in g.evidence]
        for name, ranking in found.items():
            passages = [text[c] for c in ranking]
            rows[name].append(
                retrieval_scores(passages, facts)
                | {"recall@4": context_recall(passages[:4], facts), "recall@10": context_recall(passages[:10], facts)}
            )
            times[name].append(spent[name] * 1000)
        if i % 30 == 0:
            print(f"  {i}/{len(test)}", flush=True)
    index.close()

    metrics = ("hits@4", "hits@10", "mrr@10", "recall@4", "recall@10")
    report: dict[str, Any] = {
        "machine": os.environ.get("RUN_MACHINE") or f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs",
        "questions": len(test),
        "chunks": len(chunks),
        "embedding_model": settings.embedding_model,
        "candidates": CANDIDATES,
        "vm_usd_per_hour": VM_USD_PER_HOUR,
        "systems": {
            name: {m: round(statistics.mean(r[m] for r in rows[name]), 4) for m in metrics}
            | {
                "p50_ms": round(percentile(times[name], 0.5), 1),
                "p95_ms": round(percentile(times[name], 0.95), 1),
                "vm_usd_per_1000_queries": round(statistics.mean(times[name]) / 3600 * VM_USD_PER_HOUR, 4),
            }
            for name in LABELS
        },
        "minus_bm25": {
            name: {m: paired_bootstrap([r[m] for r in rows[name]], [r[m] for r in rows[BASELINE]]) for m in metrics}
            for name in LABELS
            if name != BASELINE
        },
    }
    out = ROOT / "results" / "retrieval"
    out.mkdir(parents=True, exist_ok=True)
    (out / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
