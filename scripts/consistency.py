"""Does the answer stay the same? Ask again with the same records, and with the records in reverse order.

    python scripts/consistency.py             # needs the local model server; writes <dir>/consistency.json
    python scripts/consistency.py --check     # recompute the summary from the committed answers

The records are the ones that the control system (pgvector, no agent) used in the comparison run, so retrieval
is fixed and only the model is under test. The model cache is off. "Same answer" means the same short answer
after lower case and punctuation are removed.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import random
import re
import sys
import tempfile
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from brief import LOCAL_DEFAULTS  # noqa: E402

from provenant.dataset import load_gold  # noqa: E402
from provenant.evaluator import score_one  # noqa: E402
from provenant.systems import ContextItem, SystemAnswer  # noqa: E402

RUN_DIR = ROOT / "results" / "agent" / "cloud-qwen2.5-1.5b"
BASE_SYSTEM = "pgvector_rag"
QUESTIONS = 40
SEED = 42


def normal(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9 ]+", " ", text.casefold()).split())


def reversed_order(items: list[ContextItem]) -> list[ContextItem]:
    return [it.model_copy(update={"n": n}) for n, it in enumerate(reversed(items), 1)]


def base_answers(folder: Path) -> dict[str, SystemAnswer]:
    rows = (folder / "runs" / f"{BASE_SYSTEM}.jsonl").read_text(encoding="utf-8").splitlines()
    return {r["qid"]: SystemAnswer.model_validate(r["answer"]) for r in map(json.loads, filter(None, rows))}


def summary(rows: list[dict[str, Any]], base: dict[str, SystemAnswer]) -> dict[str, Any]:
    gold = {g.qid: g for g in load_gold()}

    def right(row: dict[str, Any], field: str) -> bool:
        answer = row[field]
        fake = base[row["qid"]].model_copy(
            update={"answer": answer["answer"], "abstained": answer["abstained"], "response": answer["response"]}
        )
        return bool(score_one(fake, gold[row["qid"]], {})["official"])

    n = len(rows)
    same = sum(normal(r["first"]["answer"]) == normal(r["again"]["answer"]) for r in rows)
    swapped = sum(normal(r["first"]["answer"]) == normal(r["reversed"]["answer"]) for r in rows)
    return {
        "questions": n,
        "same_answer_same_order": same,
        "same_answer_reversed_order": swapped,
        "correct_first": sum(right(r, "first") for r in rows),
        "correct_again": sum(right(r, "again") for r in rows),
        "correct_reversed": sum(right(r, "reversed") for r in rows),
    }


async def ask(folder: Path, base: dict[str, SystemAnswer]) -> list[dict[str, Any]]:
    os.environ["ARTIFACTS_DIR"] = tempfile.mkdtemp(prefix="no-model-cache-")
    from provenant.config import get_settings, seed_everything
    from provenant.generator import Generator, is_abstention, parse_answer
    from provenant.llm import LLMClient

    seed_everything()
    settings = get_settings()
    gold = {g.qid: g for g in load_gold()}
    with_records = sorted(q for q, a in base.items() if a.context and not a.error)
    qids = sorted(random.Random(SEED).sample(with_records, min(QUESTIONS, len(with_records))))

    async def one(question: str, items: list[ContextItem], generator: Generator) -> dict[str, Any]:
        completion, _ = await generator.generate(question, items)
        answer, _evidence = parse_answer(completion.text)
        return {"answer": answer, "abstained": is_abstention(answer), "response": completion.text}

    rows = []
    for i, qid in enumerate(qids, 1):
        first = base[qid]
        question = gold[qid].query
        # A new client for each call: its cache folder is new and empty, so the model really answers.
        fresh = [
            Generator(LLMClient(settings.model_copy(update={"artifacts_dir": Path(tempfile.mkdtemp())})))
            for _ in range(2)
        ]
        rows.append(
            {
                "qid": qid,
                "first": {"answer": first.answer, "abstained": first.abstained, "response": first.response},
                "again": await one(question, first.context, fresh[0]),
                "reversed": await one(question, reversed_order(first.context), fresh[1]),
            }
        )
        print(f"  {i}/{len(qids)}", flush=True)
    return rows


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, default=RUN_DIR)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    for name, value in LOCAL_DEFAULTS.items():
        os.environ.setdefault(name, value)
    out = args.dir / "consistency.json"
    base = base_answers(args.dir)
    if args.check:
        saved = json.loads(out.read_text(encoding="utf-8"))
        ok = saved["summary"] == summary(saved["rows"], base)
        print("CHECK PASS" if ok else "CHECK FAIL: the committed summary does not reproduce")
        return 0 if ok else 1
    rows = await ask(args.dir, base)
    result = {"base_system": BASE_SYSTEM, "seed": SEED, "summary": summary(rows, base), "rows": rows}
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
