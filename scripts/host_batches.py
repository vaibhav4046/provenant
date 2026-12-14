"""Host mode helper: split results/host/pending.jsonl into batches for the host AI, skipping answered keys.

  python scripts/host_batches.py --size 25      -> results/host/batches/batch_NNN.jsonl
The host AI answers each batch into results/host/answers_batch_NNN.jsonl ({"key", "text"} per line); then rerun
scripts/run_eval.py with the same arguments to score.
"""

from __future__ import annotations

import argparse
import json
import random
from pathlib import Path

HOST = Path(__file__).resolve().parents[1] / "results" / "host"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--size", type=int, default=25)
    ap.add_argument("--sweep", action="store_true", help="final pass: re-batch every unanswered prompt, waves included")
    a = ap.parse_args()
    done = set()
    for f in HOST.glob("answers*.jsonl"):
        for line in f.read_text(encoding="utf-8").splitlines():
            try:
                done.add(json.loads(line)["key"])
            except (ValueError, KeyError):
                continue
    for f in [] if a.sweep else HOST.glob("waves/*/batch_*.jsonl"):  # already handed to an answering wave
        for line in f.read_text(encoding="utf-8").splitlines():
            if line.strip():
                done.add(json.loads(line)["key"])
    rows, seen = [], set()
    for line in (HOST / "pending.jsonl").read_text(encoding="utf-8").splitlines():
        r = json.loads(line)
        if r["key"] not in done and r["key"] not in seen:
            seen.add(r["key"])
            rows.append(r)
    random.Random(7).shuffle(rows)  # mix systems and questions so a batch reveals nothing about which system is which
    out = HOST / "batches"
    out.mkdir(parents=True, exist_ok=True)
    for old in out.glob("batch_*.jsonl"):
        old.unlink()
    for i in range(0, len(rows), a.size):
        with (out / f"batch_{i // a.size:03d}.jsonl").open("w", encoding="utf-8") as f:
            for r in rows[i : i + a.size]:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(f"{len(rows)} unanswered prompts -> {len(range(0, len(rows), a.size))} batches in {out}")


if __name__ == "__main__":
    main()
