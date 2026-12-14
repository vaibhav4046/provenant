"""Score the persona suite: plain AI (before) vs the same AI + Provenant (after).

Inputs: results/personas/tasks.json and results/personas/{before,after}.json — lists of
{"id", "answer", "citations": [..], "verified": bool|null, "directive": str|null, "tokens": int|null}.
Writes results/personas/scorecard.json and scorecard.md. Strict scoring (stricter than the official any-token rule):
yes/no must match exactly; names must contain every gold word; unanswerable questions must abstain.
"""

from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from provenant.evaluator import normalize  # noqa: E402
from provenant.generator import is_abstention  # noqa: E402

D = ROOT / "results" / "personas"


def correct(answer: str, gold: str) -> bool:
    a, g = normalize(answer), normalize(gold)
    if gold.startswith("Insufficient"):
        return is_abstention(answer)
    if g in ("yes", "no"):
        return a.split()[:1] == [g]
    return bool(g) and set(g.split()) <= set(a.split())


def score(name: str, tasks: dict[str, dict]) -> dict:
    rows = {r["id"]: r for r in json.loads((D / f"{name}.json").read_text(encoding="utf-8"))}
    gold_rows = [t for t in tasks.values() if t["gold"]]
    ok = [t["id"] for t in gold_rows if t["id"] in rows and correct(rows[t["id"]].get("answer", ""), t["gold"])]
    nulls = [t for t in gold_rows if t["gold"].startswith("Insufficient")]
    halluc = [t["id"] for t in nulls if t["id"] in rows and not is_abstention(rows[t["id"]].get("answer", ""))]
    cited = [r for r in rows.values() if r.get("citations")]
    verified = [r for r in rows.values() if r.get("verified")]
    gated = [r for r in rows.values() if r.get("directive") == "HALT_FOR_HUMAN_DECISION"]
    return {
        "answered": len(rows),
        "gold_correct": f"{len(ok)}/{len(gold_rows)}",
        "unanswerable_hallucinated": f"{len(halluc)}/{len(nulls)}",
        "answers_with_citations": f"{len(cited)}/{len(rows)}",
        "citations_machine_verified": f"{len(verified)}/{len(rows)}",
        "routed_to_human": len(gated),
        "correct_ids": ok,
        "hallucinated_ids": halluc,
    }


def main() -> None:
    tasks = {t["id"]: t for t in json.loads((D / "tasks.json").read_text(encoding="utf-8"))}
    names = ["before_sonnet", "before_opus", "before_fable", "after_haiku", "after_sonnet"]
    card = {n: score(n, tasks) for n in names if (D / f"{n}.json").exists()}
    (D / "scorecard.json").write_text(json.dumps(card, indent=2), encoding="utf-8")
    keys = [
        "gold_correct",
        "unanswerable_hallucinated",
        "answers_with_citations",
        "citations_machine_verified",
        "routed_to_human",
    ]
    lines = ["| | " + " | ".join(card) + " |", "|---|" + "---|" * len(card)]
    lines += [f"| {k} | " + " | ".join(str(card[n][k]) for n in card) + " |" for k in keys]
    (D / "scorecard.md").write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines))


if __name__ == "__main__":
    main()
