"""Report: the LangGraph agent against the current pipeline and a no-agent control, on the same questions.

    python scripts/agent_compare.py             # reads <dir>/runs/*.jsonl, writes <dir>/comparison.{json,md}
    python scripts/agent_compare.py --check     # recompute from the committed answers; exit 1 if a number differs

<dir> is one run on one model and one machine (default: RUN_DIR). <dir>/run.json says which questions, model
and machine. The answers come from scripts/run_eval.py (see scripts/agent_eval.sh). The script stops if a
system did not answer every question of the run, or if one system has answers from two configurations.
The framework-overhead block uses STUB components (no model, no database): it measures only what LangGraph
adds around the same nodes, and its milliseconds depend on the machine, so --check does not compare it.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from run_eval import stratified_sample  # noqa: E402

from provenant.agent import AgentSystem  # noqa: E402
from provenant.baselines.index import Chunk  # noqa: E402
from provenant.config import ROOT  # noqa: E402
from provenant.cost_tracker import Price  # noqa: E402
from provenant.dataset import load_corpus, load_gold, load_split  # noqa: E402
from provenant.evaluator import aggregate, paired_bootstrap, score_one  # noqa: E402
from provenant.generator import Generator  # noqa: E402
from provenant.llm import Completion  # noqa: E402
from provenant.systems import SystemAnswer  # noqa: E402

RUN_DIR = ROOT / "results" / "agent" / "cloud-qwen2.5-1.5b"
AGENT = "langgraph_agent"
# A 4-vCPU cloud VM of about the size of the run machine: Azure D4s v5, Linux, uksouth, from the Azure Retail
# Prices API, read on 2026-12-28. It turns seconds into money for a model that has no price for each token.
VM_USD_PER_HOUR = 0.222
# Dumb baselines: one fixed answer for every question. A system that does not beat these adds no value.
FIXED_ANSWERS = ("Yes", "No", "Insufficient information.")
SYSTEMS = {
    "provenant_hydradb": "Current pipeline (HydraDB graph)",
    "pgvector_rag": "Control: pgvector, no agent",
    AGENT: "LangGraph agent (pgvector)",
}


def load_runs(folder: Path, qids: list[str]) -> dict[str, dict[str, SystemAnswer]]:
    """The answers of one run. Every system must have every question, from one configuration."""
    out: dict[str, dict[str, SystemAnswer]] = {}
    for name in SYSTEMS:
        path = folder / f"{name}.jsonl"
        rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x] if path.exists() else []
        rows = [r for r in rows if r["qid"] in set(qids)]
        fingerprints = sorted({r["fingerprint"] for r in rows})
        if len(fingerprints) > 1:
            raise SystemExit(f"{name}: answers from {len(fingerprints)} configurations {fingerprints}. Not compared.")
        answers = {r["qid"]: SystemAnswer.model_validate(r["answer"]) for r in rows}  # a re-run replaces a row
        if missing := [q for q in qids if q not in answers]:
            raise SystemExit(f"{name}: incomplete run, {len(missing)} of {len(qids)} questions have no answer.")
        out[name] = answers
    return out


class _Stub:
    price = Price(0.0, 0.0)

    async def complete(self, messages: list[dict[str, str]], **_: Any) -> Completion:
        return Completion("Answer: Insufficient information.\nEvidence: none", 1, 1, 0.0, 0.0, True)

    async def embed(self, texts: list[str], **_: Any) -> np.ndarray:
        return np.zeros((len(texts), 4), dtype="float32")

    def search(self, qvec: np.ndarray, k: int) -> list[tuple[Chunk, float]]:
        return [(Chunk(f"c{i}", "d", "u", "s", "2023-10-01", "t", "text " * 400), 1.0) for i in range(k)]


async def overhead(reps: int = 100) -> dict[str, float]:
    """Median milliseconds for one full plan-retrieve-generate-refine-retrieve-generate run, stub components."""
    stub = _Stub()
    agent = AgentSystem(stub, stub, Generator(stub))  # type: ignore[arg-type]
    times: dict[str, list[float]] = {"langgraph": [], "plain": []}
    for _ in range(reps):
        for name, run in (("langgraph", agent.run_graph), ("plain", agent.run_plain)):
            t0 = time.perf_counter()
            await run("Which company did Acme buy?")
            times[name].append((time.perf_counter() - t0) * 1000)
    med = {k: round(statistics.median(v), 2) for k, v in times.items()}
    return {"reps": reps, **med, "added_ms": round(med["langgraph"] - med["plain"], 2)}


def build_report(runs: dict[str, dict[str, SystemAnswer]], qids: list[str]) -> dict[str, Any]:
    present = list(SYSTEMS)
    gold = {g.qid: g for g in load_gold()}
    url_of = {a.doc_id: a.url for a in load_corpus()}
    rows = {n: [score_one(runs[n][q], gold[q], url_of) for q in qids] for n in present}
    systems = {}
    for n in present:
        agg = aggregate(rows[n])
        answers = [runs[n][q] for q in qids]
        systems[n] = {
            "official": agg["official"],
            "em": agg["em"],
            "hits@4": agg["retrieval"]["hits@4"],
            "hits@10": agg["retrieval"]["hits@10"],
            "abstention_f1": agg["abstention"]["f1"],
            "answered": agg["citations"]["answered"],
            "citation_integrity": agg["citations"]["integrity_rate"],
            "errors": agg["errors"],
            "llm_calls_per_question": round(
                statistics.mean((a.graph or {}).get("llm_calls", 0 if a.usage.prompt_tokens == 0 else 1)
                                for a in answers), 2
            ),
            "prompt_tokens_per_question": agg["cost"]["prompt_tokens_per_query"],
            "latency_p50_s": round(agg["latency_ms"]["p50"] / 1000, 1),
            "latency_p95_s": round(agg["latency_ms"]["p95"] / 1000, 1),
            "tokens_per_1000_questions": round(
                1000 * (agg["cost"]["prompt_tokens_per_query"] + agg["cost"]["completion_tokens_per_query"])
            ),
            "vm_usd_per_1000_questions": round(agg["latency_ms"]["mean"] / 1000 * 1000 / 3600 * VM_USD_PER_HOUR, 2),
            "by_type": {t: v["official"] for t, v in agg["by_type"].items()},
        }
    against = {}
    for n in present:
        if n == AGENT:
            continue
        lost = [q for q, a, b in zip(qids, rows[AGENT], rows[n], strict=True) if b["official"] and not a["official"]]
        won = [q for q, a, b in zip(qids, rows[AGENT], rows[n], strict=True) if a["official"] and not b["official"]]
        against[n] = {
            metric: paired_bootstrap(
                [float(r[metric]) for r in rows[AGENT]], [float(r[metric]) for r in rows[n]]
            )
            for metric in ("official", "em")
        } | {"agent_worse_qids": lost, "agent_better_qids": won}
    fixed = {}
    for text in FIXED_ANSWERS:
        template = runs[present[0]]
        answers = [
            template[q].model_copy(update={"answer": text, "abstained": text.startswith("Insufficient")})
            for q in qids
        ]
        fixed[text] = aggregate([score_one(a, gold[a.qid], url_of) for a in answers])["official"]
    return {
        "questions": len(qids),
        "qids": qids,
        "systems": systems,
        "agent_minus": against,
        "fixed_answer_baselines": fixed,
    }


def markdown(report: dict[str, Any]) -> str:
    names = list(report["systems"])
    keys = [k for k in report["systems"][names[0]] if k != "by_type"]
    head = "| Metric | " + " | ".join(SYSTEMS[n] for n in names) + " |"
    run = report["run"]
    lines = [
        f"Model: {run['model']}. Machine: {run['machine']}. Run date: {run['date']}.",
        f"Questions: {report['questions']} from {run['split']} (stratified sample, seed {run['seed']}), "
        "the same for every system.",
        "",
        head,
    ]
    lines.append("|---" * (len(names) + 1) + "|")
    lines += [f"| {k} | " + " | ".join(str(report["systems"][n][k]) for n in names) + " |" for k in keys]
    types = sorted({t for n in names for t in report["systems"][n]["by_type"]})
    lines += [
        f"| official: {t} | " + " | ".join(str(report["systems"][n]["by_type"].get(t, "-")) for n in names) + " |"
        for t in types
    ]
    lines.append("")
    fixed = ", ".join(f"'{k}' {v}" for k, v in report["fixed_answer_baselines"].items())
    lines += [f"Dumb baselines, one fixed answer for every question (official score): {fixed}.", ""]
    for n, d in report["agent_minus"].items():
        o = d["official"]
        lines.append(
            f"- Agent minus {SYSTEMS[n]}: {o['delta'] * 100:+.1f} points (95% CI {o['ci_low'] * 100:+.1f} to "
            f"{o['ci_high'] * 100:+.1f}). Agent worse on {len(d['agent_worse_qids'])} questions, better on "
            f"{len(d['agent_better_qids'])}."
        )
    ov = report["framework_overhead_stub"]
    lines += [
        "",
        f"Framework overhead (STUB model and index, {ov['reps']} runs): LangGraph {ov['langgraph']} ms, plain "
        f"Python {ov['plain']} ms, difference {ov['added_ms']} ms for one question.",
    ]
    return "\n".join(lines) + "\n"


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, default=RUN_DIR, help="folder of one run: run.json and runs/")
    ap.add_argument("--check", action="store_true", help="compare with the committed comparison.json, write nothing")
    args = ap.parse_args()
    folder = args.dir
    run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    split = load_split(run["split"], load_gold())
    qids = [g.qid for g in stratified_sample(split, run["sample"], run["seed"])]
    report = {"run": run, **build_report(load_runs(folder / "runs", qids), qids)}
    if args.check:
        saved = json.loads((folder / "comparison.json").read_text(encoding="utf-8"))
        saved.pop("framework_overhead_stub")
        differ = [k for k in saved.keys() | report.keys() if saved.get(k) != report.get(k)]
        print(f"CHECK FAIL: {sorted(differ)} differ" if differ else "CHECK PASS: the committed numbers reproduce")
        return 1 if differ else 0
    report["framework_overhead_stub"] = await overhead()
    (folder / "comparison.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    text = markdown(report)
    (folder / "comparison.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
