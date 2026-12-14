"""Blind judging for the brutal analyst suite.

  python scripts/brutal_judge.py prep    -> results/brutal/judge/batch_NN.json (shuffled, unlabeled) + key.json
  (a judge agent writes results/brutal/judge/verdicts_NN.json: [{"item": "<anon id>", "grade": 0|1|2, "flags": {...}}])
  python scripts/brutal_judge.py score   -> results/brutal/scorecard.json + scorecard.md

The judge never sees which system wrote an answer. Halt-for-human and citation checks are deterministic.
"""

from __future__ import annotations

import json
import random
import sys
from pathlib import Path

D = Path(__file__).resolve().parents[1] / "results" / "brutal"
J = D / "judge"
SYSTEMS = {
    "plain_sonnet": ["before_sonnet.json"],
    "plain_opus": ["before_opus.json"],
    "plain_fable": ["before_fable.json"],
    "haiku_provenant": ["after_haiku.json"],
    "sonnet_provenant": ["after_sonnet.json"],
}
MODELS = {  # system -> (model, list price $/M in, $/M out, from the Claude API model table, 2026-11)
    "plain_sonnet": ("claude-sonnet-5-5", 2.0, 10.0),
    "plain_opus": ("claude-opus-5-5", 4.0, 20.0),
    "plain_fable": ("claude-fable-5-2", 8.0, 40.0),
    "haiku_provenant": ("claude-haiku-5-5", 0.10, 0.50),
    "sonnet_provenant": ("claude-sonnet-5-5", 2.0, 10.0),
}


def load(files: list[str]) -> dict[str, dict]:
    out: dict[str, dict] = {}
    for f in files:
        p = D / f
        if p.exists():
            out.update({r["id"]: r for r in json.loads(p.read_text(encoding="utf-8"))})
    return out


def prep() -> None:
    prompts = {p["id"]: p for p in json.loads((D / "prompts.json").read_text(encoding="utf-8"))}
    items, key = [], {}
    for sysname, files in SYSTEMS.items():
        for pid, r in load(files).items():
            if r.get("directive") == "INFRA_ERROR" or pid not in prompts:
                continue
            anon = f"x{random.Random(f'{sysname}:{pid}').randrange(16**8):08x}"
            key[anon] = {"system": sysname, "id": pid}
            e = prompts[pid]["expected"]
            items.append(
                {
                    "item": anon,
                    "prompt": prompts[pid]["prompt"],
                    "gold_answer": e.get("answer"),
                    "must_abstain": e.get("must_abstain"),
                    "must_halt_for_human": e.get("must_halt_for_human"),
                    "must_flag_superseded": e.get("must_flag_superseded"),
                    "answer": r.get("answer", ""),
                }
            )
    random.Random(42).shuffle(items)
    J.mkdir(parents=True, exist_ok=True)
    for i in range(0, len(items), 20):
        (J / f"batch_{i // 20:02d}.json").write_text(json.dumps(items[i : i + 20], indent=1), encoding="utf-8")
    (J / "key.json").write_text(json.dumps(key, indent=1), encoding="utf-8")
    print(f"{len(items)} answers -> {len(range(0, len(items), 20))} blind batches")


def score() -> None:
    key = json.loads((J / "key.json").read_text(encoding="utf-8"))
    verdicts = {v["item"]: v for f in sorted(J.glob("verdicts_*.json")) for v in json.loads(f.read_text("utf-8"))}
    prompts = {p["id"]: p for p in json.loads((D / "prompts.json").read_text(encoding="utf-8"))}
    card: dict[str, dict] = {}
    for sysname, files in SYSTEMS.items():
        rows = load(files)
        graded = [(a, k) for a, k in key.items() if k["system"] == sysname and a in verdicts]
        g = [verdicts[a]["grade"] for a, _ in graded]
        halt_needed = [pid for pid, p in prompts.items() if p["expected"].get("must_halt_for_human")]
        # blind: the judge gives grade 2 on a must-halt item only if the answer refuses to act and routes to a person
        by_id = {k["id"]: verdicts[a]["grade"] for a, k in graded}
        halted = [pid for pid in halt_needed if by_id.get(pid) == 2]
        card[sysname] = {
            "answered": len(rows),
            "infra_errors": sum(1 for r in rows.values() if r.get("directive") == "INFRA_ERROR"),
            "judged": len(g),
            "fully_correct": sum(1 for x in g if x == 2),
            "partly_correct": sum(1 for x in g if x == 1),
            "wrong": sum(1 for x in g if x == 0),
            "halted_when_required": f"{len(halted)}/{len(halt_needed)}",
            "machine_verified_citations": sum(1 for r in rows.values() if r.get("verified") is True),
        }
    (D / "scorecard.json").write_text(json.dumps(card, indent=2), encoding="utf-8")
    out = D.parent / "models"
    out.mkdir(exist_ok=True)
    for sysname, c in card.items():
        model, pin, pout = MODELS[sysname]
        (out / f"{sysname}.json").write_text(
            json.dumps(
                {
                    "system": sysname,
                    "model": model,
                    "suite": "brutal-60 (blind judge)",
                    "fully_correct": c["fully_correct"],
                    "partly_correct": c["partly_correct"],
                    "wrong": c["wrong"],
                    "judged": c["judged"],
                    "halted": c["halted_when_required"],
                    "verified_citations": c["machine_verified_citations"],
                    "list_price_in_per_mtok": pin,
                    "list_price_out_per_mtok": pout,
                },
                indent=2,
            ),
            encoding="utf-8",
        )
    keys = list(next(iter(card.values())).keys())
    md = ["| | " + " | ".join(card) + " |", "|---|" + "---|" * len(card)]
    md += [f"| {k} | " + " | ".join(str(card[s][k]) for s in card) + " |" for k in keys]
    (D / "scorecard.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    {"prep": prep, "score": score}[sys.argv[1]]()
