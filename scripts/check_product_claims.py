"""The product pages may only quote and count the blind runs. This checks them; it runs no model.

    python scripts/check_product_claims.py     # prints the halt counts, exit 1 on a claim from the wrong run

Background: results/contaminated_unblinded/ holds early runs in which the answering model could see the gold
answers. Its numbers and answers are not evidence. results/brutal/ holds the blind runs.
"""

from __future__ import annotations

import json
import re
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BRUTAL = ROOT / "results" / "brutal"
PAGES = ("README.md", "RESEARCH.md", "docs/USE_CASES.md", "docs/USE_CASES_CARDS.json", "web/public/use-cases.json")
# Text that only the unblinded run supports.
WRONG_RUN = ("38 of 60", "10 of 10", "after_haiku_1.json", "after_haiku_2.json", "every paid market paused")
QUOTING_PAGE = "docs/USE_CASES.md"
MARKER = "AI + Provenant"
MIN_QUOTE = 25


def halt_counts() -> dict[str, dict[str, int]]:
    """The directive that each run recorded, against what each prompt required.

    For name checks the run's instructions (results/blind/AFTER_ARM_PROMPT.md) recorded "SCREENING", and the
    tool's reply was not kept. So "halted_when_required" can be lower than what the tool ordered.
    """
    prompts = json.loads((BRUTAL / "prompts.json").read_text(encoding="utf-8"))
    need = {p["id"] for p in prompts if p["expected"].get("must_halt_for_human")}
    out = {}
    for name in ("after_haiku", "after_sonnet"):
        rows = json.loads((BRUTAL / f"{name}.json").read_text(encoding="utf-8"))
        halts = Counter(r["id"] in need for r in rows if r["directive"] == "HALT_FOR_HUMAN_DECISION")
        out[name] = {
            "halt_required": len(need),
            "halted_when_required": halts[True],
            "recorded_screening_when_required": sum(r["id"] in need and r["directive"] == "SCREENING" for r in rows),
            "halt_not_required": len(rows) - len(need),
            "halted_when_not_required": halts[False],
        }
    return out


def squash(text: str) -> str:
    return " ".join(text.replace("**", "").split())


def quotes_on(line: str) -> list[str]:
    return [q for q in re.findall(r'"([^"]*)"', line) if len(q) >= MIN_QUOTE]


def problems() -> list[str]:
    out = []
    for page in PAGES:
        text = (ROOT / page).read_text(encoding="utf-8")
        out += [f"{page}: contains {bad!r}" for bad in WRONG_RUN if bad in text]
    # What a quote on the page may come from: the blind answers, the prompts, or the blind judge's notes.
    answers = squash(
        " ".join(
            str(row.get(key, ""))
            for path in [*BRUTAL.glob("after_*.json"), *BRUTAL.glob("before_*.json"), BRUTAL / "prompts.json",
                         *(BRUTAL / "judge").glob("verdicts_*.json")]
            for row in json.loads(path.read_text(encoding="utf-8"))
            for key in ("answer", "prompt", "reason", "why", "note")
        )
    )  # fmt: skip
    for n, line in enumerate((ROOT / QUOTING_PAGE).read_text(encoding="utf-8").splitlines(), 1):
        if MARKER not in line:
            continue
        for quote in quotes_on(line):
            # "..." marks words that were left out; each part must be in a blind answer.
            parts = [p.strip(" .,;:") for p in quote.split("...")]
            if any(squash(p) not in answers for p in parts if len(p) >= 12):
                out.append(f"{QUOTING_PAGE}:{n}: not in a blind answer: {quote[:80]!r}")
    for page in ("docs/USE_CASES_CARDS.json", "web/public/use-cases.json"):
        cards = json.loads((ROOT / page).read_text(encoding="utf-8"))
        out += [f"{page}: proof file {c['proof']} does not exist" for c in cards if not (ROOT / c["proof"]).exists()]
    if (ROOT / "docs/USE_CASES_CARDS.json").read_bytes() != (ROOT / "web/public/use-cases.json").read_bytes():
        out.append("web/public/use-cases.json differs from docs/USE_CASES_CARDS.json")
    return out


def main() -> int:
    print(json.dumps(halt_counts(), indent=2))
    found = problems()
    for line in found:
        print(f"PROBLEM {line}")
    print(f"CHECK FAIL: {len(found)} problems" if found else "CHECK PASS")
    return 1 if found else 0


if __name__ == "__main__":
    sys.exit(main())
