"""Export captured preference pairs as TRL DPO JSONL (train/val). No training happens here.

  python scripts/export_dpo_dataset.py [--in artifacts/preference_pairs.jsonl] [--out artifacts/dpo]
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from provenant import preference_logger as pl  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--in", dest="src", type=Path, default=pl.PATH)
    ap.add_argument("--out", type=Path, default=Path("artifacts/dpo"))
    ap.add_argument("--val-frac", type=float, default=0.1)
    a = ap.parse_args()
    recs, bad = pl.read_pairs(a.src)
    recs = [{**r, **{k: pl.scrub(r[k]) for k in ("prompt", "chosen", "rejected")}} for r in recs]
    train, val = pl.split(recs, a.val_frac)
    a.out.mkdir(parents=True, exist_ok=True)
    for name, rows in (("train", train), ("val", val)):
        with (a.out / f"{name}.jsonl").open("w", encoding="utf-8") as f:
            for r in rows:
                f.write(json.dumps(r, ensure_ascii=False) + "\n")
    print(json.dumps({"train": len(train), "val": len(val), "invalid_lines_skipped": bad, "out": str(a.out),
                      "format": "TRL DPOTrainer: prompt / chosen / rejected",
                      "training": "offline on the customer's own hardware (e.g. QLoRA + DPO); not run by Provenant"},
                     indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
