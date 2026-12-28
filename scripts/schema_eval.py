"""Does the model return JSON that a program can use? Asked for it in words, against forced by a schema.

    python scripts/schema_eval.py             # needs the local model server; writes <dir>/schema.json
    python scripts/schema_eval.py --check     # recompute the summary from the committed model outputs

The records are the ones of the control system in the comparison run. "Forced" sends the Pydantic JSON schema
to the server, which limits the tokens that the model can write (llama.cpp grammar).
"""

from __future__ import annotations

import argparse
import json
import os
import random
import sys
from pathlib import Path
from typing import Any

import httpx
from pydantic import BaseModel, ConfigDict, Field, ValidationError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from brief import LOCAL_DEFAULTS  # noqa: E402
from consistency import RUN_DIR, base_answers  # noqa: E402

from provenant import prompts  # noqa: E402
from provenant.dataset import load_gold  # noqa: E402
from provenant.evaluator import official_match  # noqa: E402
from provenant.generator import render_item  # noqa: E402

QUESTIONS = 30
SEED = 7
MODES = ("asked", "forced")


class CitedAnswer(BaseModel):
    model_config = ConfigDict(extra="forbid")
    answer: str = Field(min_length=1, max_length=300)
    citations: list[int] = Field(max_length=10)


def parse(text: str) -> CitedAnswer | None:
    try:
        return CitedAnswer.model_validate_json(text.strip(), strict=True)
    except ValidationError:
        return None


def summary(rows: list[dict[str, Any]]) -> dict[str, Any]:
    gold = {g.qid: g for g in load_gold()}
    out: dict[str, Any] = {"questions": len(rows)}
    for mode in MODES:
        parsed = [(row, parse(row[mode])) for row in rows]
        valid = [(row, a) for row, a in parsed if a is not None]
        out[mode] = {
            "valid_schema": len(valid),
            "citations_all_in_range": sum(all(1 <= n <= row["records"] for n in a.citations) for row, a in valid),
            "correct": sum(official_match(a.answer, gold[row["qid"]].answer) for row, a in valid),
        }
    return out


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, default=RUN_DIR)
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    out = args.dir / "schema.json"
    if args.check:
        saved = json.loads(out.read_text(encoding="utf-8"))
        ok = saved["summary"] == summary(saved["rows"])
        print("CHECK PASS" if ok else "CHECK FAIL: the committed summary does not reproduce")
        return 0 if ok else 1
    base = base_answers(args.dir)
    gold = {g.qid: g for g in load_gold()}
    with_records = sorted(q for q, a in base.items() if a.context and not a.error)
    qids = sorted(random.Random(SEED).sample(with_records, min(QUESTIONS, len(with_records))))
    url = os.environ.get("LLM_API_BASE", LOCAL_DEFAULTS["LLM_API_BASE"]).rstrip("/") + "/chat/completions"
    rows = []
    with httpx.Client(timeout=1800) as client:
        for i, qid in enumerate(qids, 1):
            items = base[qid].context
            records = "\n\n".join(render_item(it) for it in items)
            body: dict[str, Any] = {
                "model": os.environ.get("LLM_MODEL", LOCAL_DEFAULTS["LLM_MODEL"]),
                "temperature": 0,
                "max_tokens": 256,
                "messages": [
                    {"role": "system", "content": prompts.load("answer_json", "v1")},
                    {"role": "user", "content": f"Context records:\n{records}\n\nQuestion: {gold[qid].query}"},
                ],
            }
            row: dict[str, Any] = {"qid": qid, "records": len(items)}
            for mode in MODES:
                extra = {}
                if mode == "forced":
                    schema = CitedAnswer.model_json_schema()
                    extra = {"response_format": {"type": "json_schema", "json_schema": {"schema": schema}}}
                reply = client.post(url, json=body | extra)
                reply.raise_for_status()
                row[mode] = reply.json()["choices"][0]["message"]["content"]
            rows.append(row)
            print(f"  {i}/{len(qids)}", flush=True)
    result = {"seed": SEED, "prompt": "answer_json.v1", "summary": summary(rows), "rows": rows}
    out.write_text(json.dumps(result, indent=1) + "\n", encoding="utf-8")
    print(json.dumps(result["summary"], indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
