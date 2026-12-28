"""Train the reranker, track it with MLflow, and report it against BM25 on held-out questions.

    python scripts/train_reranker.py            # CPU, a few minutes

Data: MultiHop-RAG (public). A chunk is relevant when it holds a gold evidence sentence.
Train questions come from test_2356 MINUS the published 500-question sample. Test questions come from that
sample. So no test question is in training. The same news articles are in both, so the report also gives
the subset of test questions whose evidence sentences never occur in a training question.
"""

from __future__ import annotations

import argparse
import json
import os
import platform
import random
import sys
import time
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from run_eval import stratified_sample  # noqa: E402

from provenant.baselines.index import make_chunks  # noqa: E402
from provenant.config import ROOT, get_settings, seed_everything  # noqa: E402
from provenant.dataset import load_corpus, load_gold, load_split  # noqa: E402
from provenant.evaluator import paired_bootstrap, retrieval_scores  # noqa: E402
from provenant.rerank.bm25 import BM25  # noqa: E402
from provenant.rerank.model import BASE_MODEL, CrossEncoderScorer  # noqa: E402

CANDIDATES = 20
NEGATIVES = 4
TRAIN_MAX_LENGTH = 384
METRICS = ("hits@4", "hits@10", "mrr@10", "map@10")


def squash(s: str) -> str:
    return s.replace(" ", "").replace("\n", "")


def evaluate(rank: Any, questions: list, cands: dict[str, list[int]], texts: list[str]) -> list[dict[str, float]]:  # type: ignore[type-arg]
    rows = []
    for g in questions:
        ids = rank(g, cands[g.qid])
        rows.append(retrieval_scores([texts[i] for i in ids], [e.fact for e in g.evidence]))
    return rows


def mean(rows: list[dict[str, float]]) -> dict[str, float]:
    return {m: round(sum(r[m] for r in rows) / len(rows), 4) for m in METRICS}


def split_questions(train_n: int, test_n: int) -> tuple[list, list]:  # type: ignore[type-arg]
    """(train, test) with no question in both. scripts/retrieval_eval.py uses the same test questions."""
    split = load_split("test_2356", load_gold())
    published = {g.qid for g in stratified_sample(split, 500, 42)}
    rng = random.Random(42)
    pool = sorted((g for g in split if g.evidence and g.qid not in published), key=lambda g: g.qid)
    train = rng.sample(pool, min(train_n, len(pool)))
    held = sorted((g for g in split if g.evidence and g.qid in published), key=lambda g: g.qid)
    test = rng.sample(held, min(test_n, len(held)))
    assert not {g.qid for g in train} & {g.qid for g in test}
    return train, test


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--train-questions", type=int, default=400)
    ap.add_argument("--test-questions", type=int, default=150)
    ap.add_argument("--epochs", type=int, default=1)
    ap.add_argument("--lr", type=float, default=2e-5)
    ap.add_argument("--batch", type=int, default=8)  # 16 took about 5 GB of memory on CPU
    args = ap.parse_args()
    seed_everything()
    import torch

    torch.manual_seed(42)
    s = get_settings()
    out_dir = s.artifacts_dir / "reranker"
    report_dir = ROOT / "results" / "rerank"
    out_dir.mkdir(parents=True, exist_ok=True)
    report_dir.mkdir(parents=True, exist_ok=True)

    texts = [c.text for c in make_chunks(load_corpus())]
    squashed = [squash(t) for t in texts]
    bm25 = BM25(texts)

    train, test = split_questions(args.train_questions, args.test_questions)
    rng = random.Random(42)  # for the negative passages
    cands = {g.qid: bm25.top(g.query, CANDIDATES) for g in [*train, *test]}

    pairs: list[tuple[str, str, float]] = []
    for g in train:
        facts = [squash(e.fact) for e in g.evidence if e.fact.strip()]
        pos = [i for i in cands[g.qid] if any(f in squashed[i] for f in facts)]
        neg = [i for i in cands[g.qid] if i not in pos]
        pairs += [(g.query, texts[i], 1.0) for i in pos]
        pairs += [(g.query, texts[i], 0.0) for i in rng.sample(neg, min(NEGATIVES, len(neg)))]
    rng.shuffle(pairs)

    scorer = CrossEncoderScorer(BASE_MODEL)

    def by_model(g: Any, ids: list[int]) -> list[int]:
        scores = scorer.score(g.query, [texts[i] for i in ids])
        return [ids[j] for j in sorted(range(len(ids)), key=lambda j: (-scores[j], j))]

    print(f"train={len(train)} questions, {len(pairs)} pairs; test={len(test)} questions", flush=True)
    rows = {"bm25": evaluate(lambda _g, ids: ids, test, cands, texts)}
    rows["pretrained"] = evaluate(by_model, test, cands, texts)
    print("pretrained done", flush=True)

    model = scorer.model
    model.train()
    opt = torch.optim.AdamW(model.parameters(), lr=args.lr)
    loss_fn = torch.nn.BCEWithLogitsLoss()
    losses: list[float] = []
    t0 = time.perf_counter()
    for _epoch in range(args.epochs):
        for start in range(0, len(pairs), args.batch):
            q, p, y = zip(*pairs[start : start + args.batch], strict=True)
            logits = model(**scorer.encode(list(q), list(p), TRAIN_MAX_LENGTH)).logits.reshape(-1)
            loss = loss_fn(logits, torch.tensor(y))
            opt.zero_grad()
            loss.backward()
            opt.step()
            losses.append(float(loss.detach()))
    train_s = time.perf_counter() - t0
    model.eval()
    model.save_pretrained(out_dir / "model")
    scorer.tokenizer.save_pretrained(out_dir / "model")
    print(f"trained in {train_s:.0f}s", flush=True)
    rows["finetuned"] = evaluate(by_model, test, cands, texts)

    # Drift reference: what /rerank saw on the training questions with the final model.
    sample = train[:100]
    reference = {
        "query_words": [float(len(g.query.split())) for g in sample],
        "top_score": [max(scorer.score(g.query, [texts[i] for i in cands[g.qid][:10]])) for g in sample],
    }
    (out_dir / "reference.json").write_text(json.dumps(reference), encoding="utf-8")

    seen = {squash(e.fact) for g in train for e in g.evidence}
    unseen = [i for i, g in enumerate(test) if not any(squash(e.fact) in seen for e in g.evidence)]
    report: dict[str, Any] = {
        "data": "MultiHop-RAG (public)",
        "device": "cpu",
        "machine": os.environ.get("RUN_MACHINE") or f"{platform.system()} {platform.machine()}, {os.cpu_count()} CPUs",
        "base_model": BASE_MODEL,
        "train_questions": len(train),
        "train_pairs": len(pairs),
        "test_questions": len(test),
        "candidates": f"BM25 top-{CANDIDATES}",
        "epochs": args.epochs,
        "train_seconds": round(train_s, 1),
        "loss_first_20_mean": round(sum(losses[:20]) / len(losses[:20]), 4),
        "loss_last_20_mean": round(sum(losses[-20:]) / len(losses[-20:]), 4),
        "test": {name: mean(r) for name, r in rows.items()},
        "unseen_evidence_questions": len(unseen),
        "test_unseen_evidence": {n: mean([r[i] for i in unseen]) for n, r in rows.items()} if unseen else {},
        "finetuned_minus": {
            base: {m: paired_bootstrap([r[m] for r in rows["finetuned"]], [r[m] for r in rows[base]]) for m in METRICS}
            for base in ("bm25", "pretrained")
        },
    }
    (report_dir / "report.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    import mlflow

    mlflow.set_tracking_uri(f"sqlite:///{(ROOT / '.local' / 'mlflow.db').as_posix()}")
    (ROOT / ".local").mkdir(exist_ok=True)
    if mlflow.get_experiment_by_name("provenant-reranker") is None:  # keep artifacts out of the repo root
        mlflow.create_experiment("provenant-reranker", artifact_location=(ROOT / ".local" / "mlartifacts").as_uri())
    mlflow.set_experiment("provenant-reranker")
    with mlflow.start_run():
        mlflow.log_params({k: report[k] for k in ("base_model", "train_pairs", "epochs", "candidates", "device")})
        mlflow.log_params({"lr": args.lr, "batch": args.batch})
        for i in range(0, len(losses), 10):
            mlflow.log_metric("train_loss", losses[i], step=i)
        for name, m in report["test"].items():
            mlflow.log_metrics({f"{name}_{k.replace('@', '_at_')}": v for k, v in m.items()})
        mlflow.log_artifact(str(report_dir / "report.json"))
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
