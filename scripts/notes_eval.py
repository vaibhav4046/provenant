"""Score the notes brief on the SIMULATED notes in examples/notes_sim, plain search against the agent.

    python scripts/notes_eval.py             # needs the local model server; writes results/notes/<run>/
    python scripts/notes_eval.py --check     # recompute the scores from the committed answers

Correct: an accepted answer is in the short answer (all of them when the question says "all"). A question with
no answer in the notes is correct only when the system says it did not find one. No model judges the answers.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import re
import sys
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from brief import LOCAL_DEFAULTS  # noqa: E402

from provenant.systems import SystemAnswer  # noqa: E402

SIM = ROOT / "examples" / "notes_sim"
RUN_DIR = ROOT / "results" / "notes" / "cloud-qwen2.5-1.5b"
SYSTEMS = ("plain", "agent")


def normal(text: str) -> str:
    return " ".join(re.sub(r"[^a-z0-9.,\- ]+", " ", text.casefold()).split()).strip(" .")


def has(answer: str, accepted: str) -> bool:
    """A whole-word match, so "34" does not match "340" and "tom" does not match "tomorrow"."""
    return re.search(rf"(?<![a-z0-9]){re.escape(normal(accepted))}(?![a-z0-9]|[.,]\d)", answer) is not None


def correct(item: dict[str, Any], answer: SystemAnswer) -> bool:
    if answer.error:
        return False
    if item["answers"] is None:
        return answer.abstained
    if answer.abstained:
        return False
    found = [has(normal(answer.answer), a) for a in item["answers"]]
    return all(found) if item.get("all") else any(found)


def score(items: list[dict[str, Any]], answers: list[SystemAnswer]) -> dict[str, Any]:
    from provenant.notes import cited_files

    rows = [(i, a, correct(i, a)) for i, a in zip(items, answers, strict=True)]
    answerable = [(i, a, ok) for i, a, ok in rows if i["answers"] is not None]
    missing = [(i, a, ok) for i, a, ok in rows if i["answers"] is None]
    return {
        "questions": len(rows),
        "correct": sum(ok for *_, ok in rows),
        "answerable": len(answerable),
        "answerable_correct": sum(ok for *_, ok in answerable),
        "right_answer_and_every_right_file_cited": sum(
            ok and set(i["files"]) <= set(cited_files(a)) for i, a, ok in answerable
        ),
        "no_answer_questions": len(missing),
        "no_answer_said_not_found": sum(ok for *_, ok in missing),
        "errors": sum(1 for _, a, _ in rows if a.error),
        "wrong": [{"question": i["q"], "answer": a.answer} for i, a, ok in rows if not ok],
    }


def read_answers(path: Path) -> list[SystemAnswer]:
    return [SystemAnswer.model_validate_json(x) for x in path.read_text(encoding="utf-8").splitlines() if x]


async def ask(items: list[dict[str, Any]], folder: Path) -> None:
    from provenant.agent import AgentSystem
    from provenant.baselines.vector_rag import VectorRAG
    from provenant.config import get_settings, seed_everything
    from provenant.generator import Generator
    from provenant.llm import Embedder, LLMClient
    from provenant.notes import MemoryIndex, answer_all, load_notes, state_key

    seed_everything()
    s = get_settings()
    embedder = Embedder(s)
    chunks = load_notes(SIM / "notes")
    index = await MemoryIndex.build(chunks, embedder)
    generator = Generator(LLMClient(s))
    systems = {"plain": VectorRAG(index, embedder, generator), "agent": AgentSystem(index, embedder, generator)}  # type: ignore[arg-type]
    for name in SYSTEMS:
        system = systems[name]
        config = system.config() if isinstance(system, AgentSystem) else {"k": system.k}
        state = ROOT / ".local" / f"notes_eval_{name}.jsonl"
        answers = await answer_all(
            system, [i["q"] for i in items], state, state_key(chunks, system, config),
            lambda i, n, reused, name=name: print(f"  {name} {i}/{n}", flush=True),
        )  # fmt: skip
        text = "".join(a.model_dump_json() + "\n" for a in answers)
        (folder / f"{name}.jsonl").write_text(text, encoding="utf-8")


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, default=RUN_DIR)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    for name, value in LOCAL_DEFAULTS.items():
        os.environ.setdefault(name, value)
    items = json.loads((SIM / "questions.json").read_text(encoding="utf-8"))
    out = args.dir / "scores.json"
    if not args.check:
        args.dir.mkdir(parents=True, exist_ok=True)
        await ask(items, args.dir)
    result: dict[str, Any] = {name: score(items, read_answers(args.dir / f"{name}.jsonl")) for name in SYSTEMS}
    if args.check:
        saved = json.loads(out.read_text(encoding="utf-8"))["systems"]
        print("CHECK PASS" if saved == result else "CHECK FAIL: the committed scores do not reproduce")
        return 0 if saved == result else 1
    run = {
        "data": "SIMULATED notes and author-written questions",
        "model": os.environ["LLM_MODEL"],
        "machine": os.environ.get("RUN_MACHINE") or f"{platform.system()} {platform.machine()}",
        "date": f"{datetime.now(UTC):%Y-%m-%d}",
    }
    out.write_text(json.dumps({"run": run, "systems": result}, indent=2) + "\n", encoding="utf-8")
    print(out.read_text(encoding="utf-8"))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
