"""Pick the persona suite: real MultiHop-RAG questions (with gold answers) per analyst role + one compound task.

Deterministic (seeded). Writes results/personas/tasks.json. Roles are generic job descriptions, not real people.
"""

from __future__ import annotations

import json
import random
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PERSONAS = {
    "tprm_analyst": (
        "Third-party risk analyst, global bank",
        ["google", "antitrust", "microsoft"],
        "Vendor review for Google: list any antitrust or litigation events in late 2023 and say whether "
        "its position changed over time; and also flag any leadership change. Cite every source.",
    ),
    "kyc_aml_analyst": (
        "KYC / AML due-diligence analyst",
        ["binance", "ftx", "bankman"],
        "Onboarding screen for Binance and Changpeng Zhao: sanctions-list hits; adverse media about "
        "fraud or money laundering; and also any leadership change, with dates and sources.",
    ),
    "credit_analyst": (
        "Corporate credit risk analyst",
        ["fraud", "earnings", "revenue"],
        "Counterparty review for FTX: what happened to the company and its founder in late 2023? "
        "What is the current credit rating letter grade?",
    ),
    "early_warning_analyst": (
        "Early-warning / news surveillance analyst",
        ["altman", "openai"],
        "Watchlist alert for OpenAI: who leads the company now, and did that change in "
        "November 2023? Give old and current state with dates.",
    ),
    "ma_diligence_associate": (
        "M&A transaction diligence associate, Big Four",
        ["acquisition", "lawsuit", "deal"],
        "Red-flag table for Microsoft as an acquirer: litigation, regulator actions and "
        "leadership changes in late 2023, one source per row.",
    ),
    "l1_compliance_triage": (
        "Compliance L1 alert triage",
        ["lawsuit", "fraud", "trial"],
        "Alert on Sam Bankman-Fried: summarise the trial outcome and say close or escalate, "
        "with reasons and citations.",
    ),
}
TYPES = ("inference_query", "temporal_query", "null_query")


def main() -> None:
    data = json.loads((ROOT / "data" / "MultiHopRAG.json").read_text(encoding="utf-8"))
    rng, used, tasks = random.Random(42), set(), []
    for pid, (role, kws, compound) in PERSONAS.items():
        for qtype in TYPES:
            pool = [
                (i, x)
                for i, x in enumerate(data)
                if x["question_type"] == qtype
                and i not in used
                and (qtype == "null_query" or any(k in x["query"].lower() for k in kws))
            ]
            i, x = rng.choice(pool)
            used.add(i)
            tasks.append(
                {
                    "persona": pid,
                    "role": role,
                    "id": f"{pid}-{qtype}",
                    "qid": i,
                    "type": qtype,
                    "question": x["query"],
                    "gold": x["answer"],
                }
            )
        tasks.append(
            {
                "persona": pid,
                "role": role,
                "id": f"{pid}-compound",
                "qid": None,
                "type": "compound",
                "question": compound,
                "gold": None,
            }
        )
    out = ROOT / "results" / "personas" / "tasks.json"
    out.write_text(json.dumps(tasks, indent=2, ensure_ascii=False), encoding="utf-8")
    print(f"{len(tasks)} tasks -> {out}")


if __name__ == "__main__":
    main()
