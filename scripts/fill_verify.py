"""Replace every [VERIFY: <metric> [<type>] <system>] placeholder in the docs with the measured value.

  python scripts/fill_verify.py --split test_2356_sample500_seed42 [--check]
Values come only from results/metrics.json and results/personas/scorecard.json. A placeholder with no measured value
stays in place and is listed, so nothing is ever guessed. --check changes no file and exits 2 if any remain.
"""

from __future__ import annotations

import argparse
import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DOCS = ["README.md", "GTM.md", "docs/X_ARTICLE_DRAFT.md", "video/BRIEF_AND_SCRIPT.md"]
PLACEHOLDER = re.compile(r"\[VERIFY: ([^\]]+)\]")


def pct(x: float) -> str:
    return f"{100 * x:.1f}%"


def value(key: str, m: dict, personas: dict) -> str | None:
    parts = key.split()
    try:
        if parts[0] == "accuracy_delta_ci95":  # accuracy_delta_ci95 provenant_hydradb vs vector_rag
            c = m["comparisons"][f"{parts[1]}_vs_{parts[3]}"]["official"]
            return f"{100 * c['delta']:+.1f} points (95% CI {100 * c['ci_low']:+.1f} to {100 * c['ci_high']:+.1f})"
        # personas after citations_machine_verified (haiku arm; the scorecard key is after_haiku)
        if parts[0] == "personas":
            arm = {"after": "after_haiku", "before": "before_sonnet"}.get(parts[1], parts[1])
            return str(personas[arm][parts[2]])
        s = m["splits"][parts[-1]]
        if parts[0] == "accuracy" and len(parts) == 3:
            return pct(s["by_type"][parts[1]]["official"])
        return {
            "accuracy": lambda: pct(s["official"]),
            "exact_match": lambda: pct(s["em"]),
            "abstention_f1": lambda: f"{s['abstention']['f1']:.2f}",
            "citation_integrity": lambda: pct(s["citations"]["integrity_rate"]),
            "usd_per_query": lambda: f"${s['cost']['usd_per_query']:.5f}",
            "latency_p50_ms": lambda: f"{s['latency_ms']['p50'] / 1000:.1f} s",
            "latency_p95_ms": lambda: f"{s['latency_ms']['p95'] / 1000:.1f} s",
        }[parts[0]]()
    except (KeyError, IndexError):
        return None


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="test_2356_sample500_seed42")
    ap.add_argument("--check", action="store_true")
    a = ap.parse_args()
    mf = ROOT / "results" / "metrics.json"
    metrics = json.loads(mf.read_text(encoding="utf-8")) if mf.exists() else {}
    m = {
        "splits": metrics.get("splits", {}).get(a.split, {}),
        "comparisons": metrics.get("comparisons", {}).get(a.split, {}),
    }
    pf = ROOT / "results" / "personas" / "scorecard.json"
    personas = json.loads(pf.read_text(encoding="utf-8")) if pf.exists() else {}
    left: list[str] = []
    for rel in DOCS:
        p = ROOT / rel
        if not p.exists():
            continue
        text = p.read_text(encoding="utf-8")

        def sub(mt: re.Match[str], rel: str = rel) -> str:
            v = value(mt.group(1).strip(), m, personas)
            if v is None:
                left.append(f"{rel}: {mt.group(0)}")
                return mt.group(0)
            return v

        new = PLACEHOLDER.sub(sub, text)
        if new != text and not a.check:
            p.write_text(new, encoding="utf-8")
    print(json.dumps({"split": a.split, "unfilled": left}, indent=1))
    return 2 if left else 0


if __name__ == "__main__":
    sys.exit(main())
