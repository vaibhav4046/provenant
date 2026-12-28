"""The small model against the larger one, on the same questions, from the committed answers. No model runs.

    python scripts/model_compare.py             # writes results/agent/model_compare.json
    python scripts/model_compare.py --check     # exit 1 if the committed file does not reproduce

The questions of the larger run are a part of the small run's questions (same split, seed and stratified
sample), so each difference is between two answers to one question.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from agent_compare import RUN_DIR, SYSTEMS, load_runs  # noqa: E402
from run_eval import stratified_sample  # noqa: E402

from provenant.config import ROOT  # noqa: E402
from provenant.dataset import load_corpus, load_gold, load_split  # noqa: E402
from provenant.evaluator import aggregate, paired_bootstrap, score_one  # noqa: E402

LARGE_DIR = ROOT / "results" / "agent" / "cloud-qwen2.5-7b"
OUT = ROOT / "results" / "agent" / "model_compare.json"


def build() -> dict[str, Any]:
    small_run = json.loads((RUN_DIR / "run.json").read_text(encoding="utf-8"))
    large_run = json.loads((LARGE_DIR / "run.json").read_text(encoding="utf-8"))
    same = ("split", "seed", "machine")
    if any(small_run[k] != large_run[k] for k in same):
        raise SystemExit(f"the two runs differ in one of {same}: not compared")
    gold = {g.qid: g for g in load_gold()}
    split = load_split(large_run["split"], load_gold())
    qids = [g.qid for g in stratified_sample(split, large_run["sample"], large_run["seed"])]
    url_of = {a.doc_id: a.url for a in load_corpus()}
    runs = {"small": load_runs(RUN_DIR / "runs", qids), "large": load_runs(LARGE_DIR / "runs", qids)}
    rows = {m: {n: [score_one(r[n][q], gold[q], url_of) for q in qids] for n in SYSTEMS} for m, r in runs.items()}
    result: dict[str, Any] = {
        "questions": len(qids),
        "small_model": small_run["model"],
        "large_model": large_run["model"],
        "machine": large_run["machine"],
        "systems": {},
    }
    for name in SYSTEMS:
        entry: dict[str, Any] = {}
        for model in ("small", "large"):
            agg = aggregate(rows[model][name])
            entry[model] = {
                "official": agg["official"],
                "em": agg["em"],
                "citation_integrity": agg["citations"]["integrity_rate"],
                "latency_p50_s": round(agg["latency_ms"]["p50"] / 1000, 1),
            }
        entry["large_minus_small"] = {
            metric: paired_bootstrap(
                [float(r[metric]) for r in rows["large"][name]], [float(r[metric]) for r in rows["small"][name]]
            )
            for metric in ("official", "em")
        }
        result["systems"][name] = entry
    return result


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    text = json.dumps(build(), indent=2) + "\n"
    if args.check:
        ok = OUT.exists() and OUT.read_text(encoding="utf-8") == text
        print("CHECK PASS" if ok else "CHECK FAIL: run python scripts/model_compare.py and commit the file")
        return 0 if ok else 1
    OUT.write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(main())
