"""Report: the LangGraph agent against the current pipeline and a no-agent control, on the same questions.

    python scripts/agent_compare.py     # reads results/agent/runs/*.jsonl, writes results/agent/comparison.{json,md}

The answers come from scripts/run_eval.py with a real local model. The framework-overhead block at the end
uses STUB components (no model, no database): it measures only what LangGraph adds around the same nodes.
"""

from __future__ import annotations

import asyncio
import json
import statistics
import sys
import time
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from provenant.agent import AgentSystem  # noqa: E402
from provenant.baselines.index import Chunk  # noqa: E402
from provenant.config import ROOT  # noqa: E402
from provenant.cost_tracker import Price  # noqa: E402
from provenant.dataset import load_corpus, load_gold  # noqa: E402
from provenant.evaluator import aggregate, paired_bootstrap, score_one  # noqa: E402
from provenant.generator import Generator  # noqa: E402
from provenant.llm import Completion  # noqa: E402
from provenant.systems import SystemAnswer  # noqa: E402

AGENT = "langgraph_agent"
SYSTEMS = {
    "provenant_hydradb": "Current pipeline (HydraDB graph)",
    "pgvector_rag": "Control: pgvector, no agent",
    AGENT: "LangGraph agent (pgvector)",
}


def load_runs(folder: Path) -> dict[str, dict[str, SystemAnswer]]:
    out: dict[str, dict[str, SystemAnswer]] = {}
    for name in SYSTEMS:
        path = folder / f"{name}.jsonl"
        rows = [json.loads(x) for x in path.read_text(encoding="utf-8").splitlines() if x] if path.exists() else []
        out[name] = {r["qid"]: SystemAnswer.model_validate(r["answer"]) for r in rows}  # the last run wins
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


def build_report(runs: dict[str, dict[str, SystemAnswer]]) -> dict[str, Any]:
    present = [n for n in SYSTEMS if runs.get(n)]
    qids = sorted(set.intersection(*(set(runs[n]) for n in present)))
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
            "by_type": {t: v["official"] for t, v in agg["by_type"].items()},
        }
    against = {}
    for n in present:
        if n == AGENT or AGENT not in present:
            continue
        lost = [q for q, a, b in zip(qids, rows[AGENT], rows[n], strict=True) if b["official"] and not a["official"]]
        won = [q for q, a, b in zip(qids, rows[AGENT], rows[n], strict=True) if a["official"] and not b["official"]]
        against[n] = {
            metric: paired_bootstrap(
                [float(r[metric]) for r in rows[AGENT]], [float(r[metric]) for r in rows[n]]
            )
            for metric in ("official", "em")
        } | {"agent_worse_qids": lost, "agent_better_qids": won}
    return {"questions": len(qids), "qids": qids, "systems": systems, "agent_minus": against}


def markdown(report: dict[str, Any]) -> str:
    names = list(report["systems"])
    keys = [k for k in report["systems"][names[0]] if k != "by_type"]
    head = "| Metric | " + " | ".join(SYSTEMS[n] for n in names) + " |"
    lines = [f"Questions: {report['questions']} (same questions for every system).", "", head]
    lines.append("|---" * (len(names) + 1) + "|")
    lines += [f"| {k} | " + " | ".join(str(report["systems"][n][k]) for n in names) + " |" for k in keys]
    types = sorted({t for n in names for t in report["systems"][n]["by_type"]})
    lines += [
        f"| official: {t} | " + " | ".join(str(report["systems"][n]["by_type"].get(t, "-")) for n in names) + " |"
        for t in types
    ]
    lines.append("")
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
    folder = ROOT / "results" / "agent"
    report = build_report(load_runs(folder / "runs"))
    report["framework_overhead_stub"] = await overhead()
    (folder / "comparison.json").write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    text = markdown(report)
    (folder / "comparison.md").write_text(text, encoding="utf-8")
    print(text)
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
