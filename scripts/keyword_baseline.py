"""Is Provenant better than plain keyword search at finding the evidence? Same questions, same scorer.

  python scripts/keyword_baseline.py          # writes results/retrieval/keyword_baseline.json
  python scripts/keyword_baseline.py --check  # fails if the committed file no longer reproduces

Needs the dataset (python scripts/download_dataset.py). No model, no database: BM25 over the same
chunks, scored with the same function as the saved Provenant, vector and reranked runs.

The saved runs kept 6 passages at most (Provenant usually 4), so their "hits@10" is not a top 10.
Two comparisons are fair: hits@4, and "same budget", where keyword search gets exactly as many
passages for each question as that system used.
"""

from __future__ import annotations

import json
import statistics
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from run_eval import stratified_sample  # noqa: E402

from provenant.baselines.index import make_chunks  # noqa: E402
from provenant.dataset import load_corpus, load_gold, load_split  # noqa: E402
from provenant.evaluator import paired_bootstrap, retrieval_scores  # noqa: E402
from provenant.rerank.bm25 import BM25  # noqa: E402

OUT = ROOT / "results" / "retrieval" / "keyword_baseline.json"
SYSTEMS = ("provenant_hydradb", "vector_rag", "vector_rerank_rag")
# The configuration of the reported run. The files also hold later rows from other configurations.
MAIN_FINGERPRINT = {
    "provenant_hydradb": "8f1dd99bc88a7848",
    "vector_rag": "6f2e95e776c7064e",
    "vector_rerank_rag": "d8ef562826bdda86",
}


def main_rows(lines: list[str], fingerprint: str) -> dict:  # type: ignore[type-arg]
    """The rows of one run by question id. A later row from the same run replaces an earlier one."""
    return {r["qid"]: r for r in map(json.loads, lines) if r["fingerprint"] == fingerprint}


def measure() -> dict:  # type: ignore[type-arg]
    sample = stratified_sample(load_split("test_2356", load_gold()), 500, 42)
    asked = [g for g in sample if g.evidence]  # questions with no evidence cannot be scored on retrieval
    texts = [c.text for c in make_chunks(load_corpus())]
    index = BM25(texts)
    facts = [[e.fact for e in g.evidence] for g in asked]
    ranked = [[texts[i] for i in index.top(g.query, 10)] for g in asked]
    top4 = [retrieval_scores(passages, f)["hits@4"] for passages, f in zip(ranked, facts, strict=True)]
    report: dict = {  # type: ignore[type-arg]
        "split": "test_2356, stratified sample of 500, seed 42",
        "questions_with_evidence": len(asked),
        "keyword_bm25_hits@4": round(sum(top4) / len(asked), 4),
        "systems": {},
    }
    for name in SYSTEMS:
        lines = (ROOT / "results" / "runs" / f"{name}.jsonl").read_text(encoding="utf-8").splitlines()
        rows = main_rows(lines, MAIN_FINGERPRINT[name])
        used = [[c["text"] for c in rows[g.qid]["answer"]["context"] if c["kind"] == "passage"] for g in asked]
        theirs4 = [retrieval_scores(passages, f)["hits@4"] for passages, f in zip(used, facts, strict=True)]
        # every list here is 6 long at most, so hits@10 means "anywhere in what was handed over"
        theirs = [retrieval_scores(passages, f)["hits@10"] for passages, f in zip(used, facts, strict=True)]
        matched = [retrieval_scores(r[: len(u)], f)["hits@10"] for r, u, f in zip(ranked, used, facts, strict=True)]
        report["systems"][name] = {
            "median_passages_used": statistics.median(len(u) for u in used),
            "hits@4": {
                "score": round(sum(theirs4) / len(asked), 4),
                # positive means keyword search is ahead
                "keyword_minus_system": paired_bootstrap(top4, theirs4),
            },
            "same_budget": {
                "score": round(sum(theirs) / len(asked), 4),
                "keyword_score": round(sum(matched) / len(asked), 4),
                "keyword_minus_system": paired_bootstrap(matched, theirs),
            },
        }
    return report


def main() -> int:
    report = json.dumps(measure(), indent=2, sort_keys=True) + "\n"
    if "--check" in sys.argv[1:]:
        if not OUT.exists() or OUT.read_text(encoding="utf-8") != report:
            print(f"{OUT.relative_to(ROOT)} does not reproduce", file=sys.stderr)
            return 1
        print("keyword baseline reproduces")
        return 0
    OUT.write_text(report, encoding="utf-8", newline="\n")
    print(report)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
