"""Find benchmark rows damaged by infrastructure failures (not by the system under test).

A Provenant row is damaged when HydraDB errored (answerability verdict "error" or a graph error) so the answer was
written from no evidence. Scoring such a row as "wrong" would blame the graph idea for a database fault.

  python scripts/audit_infra.py            report only
  python scripts/audit_infra.py --drop     remove damaged rows (parked and scored) so a rerun retrieves them again
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FILES = [ROOT / "results/host/parked/provenant_hydradb.jsonl", ROOT / "results/runs/provenant_hydradb.jsonl"]


def damaged(row: dict) -> str | None:
    a = row["answer"]
    g = a.get("graph") or {}
    v = (a.get("answerability") or {}).get("verdict")
    if a.get("error"):
        return f"error: {str(a['error'])[:60]}"
    if "error" in g:
        return f"graph error: {str(g['error'])[:60]}"
    if v == "error":
        return "answerability error"
    if not a.get("abstained") and not a.get("context"):
        return "no evidence and not an abstention"
    return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--drop", action="store_true")
    a = ap.parse_args()
    total = bad = 0
    for f in FILES:
        if not f.exists():
            continue
        keep, lines = [], f.read_text(encoding="utf-8").splitlines()
        for line in lines:
            if not line.strip():
                continue
            row = json.loads(line)
            total += 1
            why = damaged(row)
            if why:
                bad += 1
                print(f"{f.name}: {row['answer']['qid']} {why}")
            else:
                keep.append(line)
        if a.drop and len(keep) != len([x for x in lines if x.strip()]):
            f.write_text("\n".join(keep) + ("\n" if keep else ""), encoding="utf-8")
    print(json.dumps({"rows": total, "damaged": bad, "dropped": a.drop and bad > 0}))
    return 2 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
