"""Run the three systems on a split, score them identically, write results/.

  make eval-smoke                         # dev_200 (the ONLY split used for tuning/calibration)
  make eval                               # test_2356, then all_2556 with --final (frozen code required)
  python scripts/run_eval.py --split dev_200 --limit 20 --systems vector_rag   # quick look

Answers are cached in results/runs/<system>.jsonl keyed by (qid, system fingerprint), so a re-run is $0
and a config change re-runs only that system. all_2556 = dev_200 + test_2356 answers, no re-generation.
Gold answers are read here, after answering, and never passed to a system.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import subprocess
import sys
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from provenant import generator, tracing  # noqa: E402
from provenant.config import ROOT, get_settings, seed_everything  # noqa: E402
from provenant.cost_tracker import BudgetExceededError  # noqa: E402
from provenant.dataset import QUESTION_TYPES, load_corpus, load_gold, load_split  # noqa: E402
from provenant.evaluator import aggregate, compare, score_one  # noqa: E402
from provenant.factory import ALL_SYSTEMS, build_systems, system_fingerprint  # noqa: E402
from provenant.generator import build_messages, citation_report, is_abstention, parse_answer  # noqa: E402
from provenant.graph_store import open_graph  # noqa: E402
from provenant.lanes import CURRENT_LANE  # noqa: E402
from provenant.llm import HOST_PENDING, DailyRateLimitError, LLMClient  # noqa: E402
from provenant.report import write_report  # noqa: E402
from provenant.systems import AnsweringSystem, SystemAnswer, Usage  # noqa: E402
from provenant.tokens import count_tokens  # noqa: E402

OURS = "provenant_hydradb"


def stratified_sample(split: list, n: int, seed: int) -> list:  # type: ignore[type-arg]
    """Largest-remainder allocation per question type so the sample keeps the split's type mix exactly; within a
    type, a seeded shuffle. Same seed -> same questions for every system and every rerun."""
    import random

    by: dict[str, list] = {}  # type: ignore[type-arg]
    for g in sorted(split, key=lambda g: g.qid):
        by.setdefault(g.question_type, []).append(g)
    n = min(n, len(split))
    quota = {t: n * len(v) / len(split) for t, v in by.items()}
    take = {t: int(q) for t, q in quota.items()}
    for t in sorted(quota, key=lambda t: quota[t] - take[t], reverse=True)[: n - sum(take.values())]:
        take[t] += 1
    rng, out = random.Random(seed), []
    for t in sorted(by):
        pool = by[t][:]
        rng.shuffle(pool)
        out += pool[: take[t]]
    return sorted(out, key=lambda g: g.qid)


def git_state() -> tuple[str, bool]:
    try:
        commit = subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
        dirty = (
            subprocess.run(["git", "diff", "--quiet", "HEAD", "--", "src", "configs", "scripts"], cwd=ROOT).returncode
            != 0
        )
        return commit, not dirty
    except (OSError, subprocess.CalledProcessError):
        return "unknown", False


class RunStore:
    def __init__(self, path: Path) -> None:
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        self.rows: dict[tuple[str, str], SystemAnswer] = {}
        if path.exists():
            for line in path.read_text(encoding="utf-8").splitlines():
                if line.strip():
                    d = json.loads(line)
                    self.rows[(d["qid"], d["fingerprint"])] = SystemAnswer.model_validate(d["answer"])

    def get(self, qid: str, fp: str) -> SystemAnswer | None:
        return self.rows.get((qid, fp))

    def put(self, fp: str, ans: SystemAnswer) -> None:
        self.rows[(ans.qid, fp)] = ans
        with self.path.open("a", encoding="utf-8") as f:
            f.write(json.dumps({"qid": ans.qid, "fingerprint": fp, "answer": ans.model_dump(mode="json")}) + "\n")


class LaneRouter:
    """Which provider lane answers each question. A question keeps its lane once any system has answered it,
    so every system answers it on the same lane (paired, like-for-like comparisons)."""

    def __init__(self, client: LLMClient, path: Path, answered_before: set[str]) -> None:
        self.client, self.path = client, path
        self.sticky: dict[str, str] = json.loads(path.read_text(encoding="utf-8")) if path.exists() else {}
        primary = client.lanes[0].name
        for qid in answered_before:  # answers from before lanes existed came from the primary lane
            self.sticky.setdefault(qid, primary)
        self.dead: set[str] = set()

    def lane_for(self, qid: str) -> str | None:
        configured = {ln.name for ln in self.client.lanes}
        if qid in self.sticky and self.sticky[qid] in configured:  # a lane from an older setup is not reused
            return None if self.sticky[qid] in self.dead else self.sticky[qid]
        for ln in self.client.lanes:  # fill lanes in the configured order
            if ln.name not in self.dead and self.client.usage.has_room(ln, 1):
                return ln.name
        return None

    def stick(self, qid: str, lane: str) -> None:
        if self.sticky.get(qid) != lane:
            self.sticky[qid] = lane
            self.path.parent.mkdir(parents=True, exist_ok=True)
            self.path.write_text(json.dumps(self.sticky, indent=1, sort_keys=True), encoding="utf-8")


async def run_paired(
    systems: dict[str, AnsweringSystem],
    stores: dict[str, RunStore],
    fps: dict[str, str],
    questions: list,  # type: ignore[type-arg]
    router: LaneRouter,
    concurrency: int,
    reuse_fps: dict[str, str] | None = None,
) -> tuple[dict[str, list[SystemAnswer]], bool]:
    """Question-major: each question is answered by every system on one lane, then the next question."""
    sem = asyncio.Semaphore(concurrency)
    parked = {n: RunStore(stores[n].path.parent.parent / "host" / "parked" / f"{n}.jsonl") for n in systems}
    out: dict[str, dict[str, SystemAnswer]] = {n: {} for n in systems}
    stopped = False
    done = 0

    async def one(q) -> None:  # type: ignore[no-untyped-def]
        nonlocal stopped, done
        pending = []
        for n in systems:
            hit = stores[n].get(q.qid, fps[n]) or await finalize_host(
                parked[n].get(q.qid, fps[n]), router.client, q.query
            )
            if hit is not None:
                if stores[n].get(q.qid, fps[n]) is None:
                    stores[n].put(fps[n], hit)
                out[n][q.qid] = hit
            elif parked[n].get(q.qid, fps[n]) is None:
                old = parked[n].get(q.qid, reuse_fps[n]) if reuse_fps else None
                if old is not None:  # same retrieval, new prompt: queue the new prompt, read the graph 0 times
                    c = await router.client.complete(build_messages(q.query, old.context), purpose="generation")
                    parked[n].put(fps[n], old.model_copy(update={"response": c.text}))
                else:
                    pending.append(n)
        if not pending or stopped:
            return
        async with sem:
            lane = router.lane_for(q.qid)
            if lane is None or stopped:
                return
            token = CURRENT_LANE.set(lane)
            try:
                for n in pending:
                    try:
                        ans = await systems[n].answer(q)
                    except BudgetExceededError as exc:
                        stopped = True
                        print(f"  STOPPED by spend circuit breaker: {exc}", file=sys.stderr)
                        return
                    except DailyRateLimitError as exc:  # nothing stored: a later run resumes on the same lane
                        router.dead.add(lane)
                        print(f"  lane {lane}: daily quota used up ({str(exc)[:160]})", file=sys.stderr)
                        return
                    except Exception as exc:  # noqa: BLE001 - a failed question is scored as wrong and reported
                        ans = SystemAnswer(
                            qid=q.qid,
                            system=n,
                            answer="",
                            response="",
                            abstained=False,
                            context=[],
                            retrieved_doc_ids=[],
                            retrieval_ms=0.0,
                            generation_ms=0.0,
                            usage=Usage(),
                            error=f"{type(exc).__name__}: {str(exc)[:500]}",
                        )
                    ans = ans.model_copy(update={"llm_lane": ans.usage.lane or lane})
                    if ans.response.startswith(HOST_PENDING):  # host mode: keep the retrieval, answer comes later
                        parked[n].put(fps[n], ans)
                        continue
                    stores[n].put(fps[n], ans)
                    out[n][q.qid] = ans
                    router.stick(q.qid, lane)
            finally:
                CURRENT_LANE.reset(token)
            done += 1
            if done % 10 == 0:
                print(f"  {done} questions done this run; lanes today: {router.client.usage.snapshot()}", flush=True)

    await asyncio.gather(*(one(q) for q in questions))
    return {n: [out[n][q.qid] for q in questions if q.qid in out[n]] for n in systems}, stopped


async def finalize_host(parked: SystemAnswer | None, client: LLMClient, question: str = "") -> SystemAnswer | None:
    """A parked host-mode answer plus the host AI's text -> the scored answer, with no second retrieval."""
    if parked is None:
        return None
    raw = parked.response
    text = client.host_answer(raw[len(HOST_PENDING) :]) if raw.startswith(HOST_PENDING) else raw
    if text is None:
        return None
    short, evidence = parse_answer(text)
    abstained = is_abstention(short)
    pt, ct = parked.usage.prompt_tokens, count_tokens(text)
    if generator.SECOND_LOOK and abstained and parked.context and question:  # one bounded revision, every system
        c = await client.complete(generator.second_look_messages(question, parked.context, text), purpose="generation")
        if c.text.startswith(HOST_PENDING):
            return None  # the review prompt is queued; the next run scores it
        pt, ct = pt + c.prompt_tokens, ct + count_tokens(c.text)
        short2, evidence2 = parse_answer(c.text)
        if not is_abstention(short2):
            text, short, evidence, abstained = c.text, short2, evidence2, False
    return parked.model_copy(
        update={
            "answer": short,
            "response": text,
            "abstained": abstained,
            "abstain_reason": "generator" if abstained else None,
            "citations": citation_report(evidence, parked.context, abstained),
            "usage": parked.usage.model_copy(
                update={"prompt_tokens": pt, "completion_tokens": ct, "usd": client.price.cost(pt, ct)}
            ),
        }
    )


async def pick_traces(
    rows: dict[str, list[dict[str, Any]]],
    answers: dict[str, dict[str, SystemAnswer]],
    gold_by: dict[str, Any],
    system: Any,
    k: int = 5,
) -> list[dict[str, Any]]:
    """Real questions where vector_rag was wrong and Provenant right: one per type first, then the rest."""
    if "vector_rag" not in rows or OURS not in rows:
        return []
    vec = {r["qid"]: r for r in rows["vector_rag"]}
    picked: list[dict[str, Any]] = []
    wins = [
        r
        for r in sorted(rows[OURS], key=lambda r: r["qid"])
        if (v := vec.get(r["qid"])) and r["official"] and not v["official"] and not r.get("error")
    ]
    # first the earliest win of each question type, then the next earliest wins, deterministic
    first = [
        next(r for r in wins if r["question_type"] == qt)
        for qt in QUESTION_TYPES
        if any(r["question_type"] == qt for r in wins)
    ]
    ordered = first + [r for r in wins if r not in first]
    for r in ordered:
        qt = r["question_type"]
        g = gold_by[r["qid"]]
        pa, va = answers[OURS][r["qid"]], answers["vector_rag"][r["qid"]]
        path: list[dict[str, Any]] = []
        if system is not None and not pa.abstained:
            fresh = await system.answer(g.question(), include_graph=True)
            path = (fresh.graph or {}).get("edges", [])
        picked.append(
            {
                "qid": r["qid"],
                "question_type": qt,
                "query": g.query,
                "gold": g.answer,
                "vector_rag": {
                    "answer": va.answer,
                    "sources": [it.url or it.id for it in va.context][:6],
                    "response": va.response,
                },
                "provenant": {
                    "answer": pa.answer,
                    "response": pa.response,
                    "abstained": pa.abstained,
                    "verdict": (pa.answerability or {}).get("verdict"),
                    "citations_ok": pa.citations.get("ok"),
                    "path": path,
                    "sources": [it.url for it in pa.context if it.url][:6],
                },
            }
        )
        if len(picked) >= k:
            break
    return picked


async def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--split", default="dev_200", help="dev_200 | test_2356 | all_2556")
    ap.add_argument("--systems", default=",".join(ALL_SYSTEMS))
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--sample", type=int, default=None, help="stratified, seeded sample of N questions")
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--concurrency", type=int, default=4)
    ap.add_argument("--final", action="store_true", help="require frozen code; write failure traces")
    ap.add_argument(
        "--reuse-retrieval-from", default=None, help="prompt version whose parked retrieval to reuse, e.g. v1"
    )
    ap.add_argument("--reuse-model", default=None, help="model of the run whose parked retrieval to reuse")
    args = ap.parse_args()
    seed_everything()
    tracing.setup()  # on only when PROVENANT_TRACE_FILE is set
    s = get_settings()
    commit, clean = git_state()
    if args.final and not clean:
        print("--final needs src/, configs/ and scripts/ committed (frozen). Commit first.", file=sys.stderr)
        return 3
    names = [n.strip() for n in args.systems.split(",") if n.strip()]
    gold = load_gold()
    split = load_split(args.split, gold)
    if args.sample:  # stratified by question type at the split's own proportions, seeded (diverse + faithful)
        split = stratified_sample(split, args.sample, args.seed)
    if args.limit:
        split = split[: args.limit]
    gold_by = {g.qid: g for g in gold}
    url_of = {a.doc_id: a.url for a in load_corpus()}
    questions = [g.question() for g in split]
    print(f"split={args.split} questions={len(questions)} systems={names}")

    rows: dict[str, list[dict[str, Any]]] = {}
    answers: dict[str, dict[str, SystemAnswer]] = {}
    incomplete: list[str] = []
    traces: list[dict[str, Any]] = []
    graph_cm = open_graph() if OURS in names else None
    graph = await graph_cm.__aenter__() if graph_cm else None
    try:
        systems, client = build_systems(names, graph=graph, settings=s)
        contract = next(iter(systems.values())).generation_contract()
        assert all(sys_.generation_contract() == contract for sys_ in systems.values()), "parity violated"
        fps = {name: system_fingerprint(system, s) for name, system in systems.items()}
        stores = {name: RunStore(s.results_dir / "runs" / f"{name}.jsonl") for name in systems}
        answered_before = {qid for st in stores.values() for (qid, _fp) in st.rows}
        router = LaneRouter(client, s.results_dir / "lanes.json", answered_before)
        print(f"lanes: {[(ln.name, ln.model) for ln in client.lanes]}")
        reuse = None
        if args.reuse_retrieval_from:
            current, look = generator.GEN_SYSTEM, generator.SECOND_LOOK
            generator.GEN_SYSTEM, generator.SECOND_LOOK = generator.GEN_SYSTEMS[args.reuse_retrieval_from], False
            model = client.model
            client.model = args.reuse_model or model  # retrieval does not depend on the answering model
            reuse = {name: system_fingerprint(system, s) for name, system in systems.items()}
            client.model = model
            generator.GEN_SYSTEM, generator.SECOND_LOOK = current, look
        got_all, stopped = await run_paired(systems, stores, fps, questions, router, args.concurrency, reuse)
        for name, got in got_all.items():
            if stopped or len(got) < len(questions):
                incomplete.append(name)
            answers[name] = {a.qid: a for a in got}
            rows[name] = [score_one(a, gold_by[a.qid], url_of) | {"system": name} for a in got]
            print(f"{name}: answered {len(got)}/{len(questions)}")
        if args.final:
            traces = await pick_traces(rows, answers, gold_by, systems.get(OURS))
    finally:
        if graph_cm:
            await graph_cm.__aexit__(None, None, None)

    split_key = args.split + (f"_sample{args.sample}_seed{args.seed}" if args.sample else "")
    split_key += f"_first{args.limit}" if args.limit else ""
    mpath = s.results_dir / "metrics.json"
    metrics = json.loads(mpath.read_text(encoding="utf-8")) if mpath.exists() else {}
    metrics.setdefault("splits", {})[split_key] = {n: aggregate(r) for n, r in rows.items() if r}
    metrics.setdefault("comparisons", {})[split_key] = compare(rows, OURS)
    metrics.setdefault("incomplete", {})[split_key] = incomplete
    ing = s.artifacts_dir / f"ingest_report_{s.hydradb_namespace}.json"
    if ing.exists():
        rep = json.loads(ing.read_text(encoding="utf-8"))
        metrics["ingestion"] = {
            "mode": rep.get("mode"),
            "extractor": rep.get("extractor"),
            "usd_one_time": rep.get("extraction_usd_one_time"),
            "graph_counts": rep.get("readiness", {}).get("counts", {}),
            "load_seconds": rep.get("graph_load", {}).get("load_seconds"),
        }
    metrics["meta"] = {
        "generated_at": datetime.now(UTC).isoformat(timespec="seconds"),
        "git_commit": commit,
        "frozen": clean,
        "contract": contract,
        "ledger": client.tracker.snapshot(),
        "lanes": {ln.name: ln.model for ln in client.lanes},
        "lanes_used": {n: dict(Counter(a.llm_lane or "primary" for a in got.values())) for n, got in answers.items()},
    }
    s.results_dir.mkdir(parents=True, exist_ok=True)
    mpath.write_text(json.dumps(metrics, indent=2, sort_keys=True), encoding="utf-8")
    if args.final:
        (s.results_dir / "failure_traces.json").write_text(json.dumps(traces, indent=2), encoding="utf-8")
    print(f"report -> {write_report(s.results_dir)}")
    for name in rows:
        m = metrics["splits"][split_key].get(name)
        if m is None:  # no answers yet (e.g. stopped by a quota before its first question)
            print(f"  {name:20s} no answers yet")
            continue
        print(
            f"  {name:20s} official={m['official']:.3f} em={m['em']:.3f} f1={m['f1']:.3f} "
            f"abstainF1={m['abstention']['f1']:.3f} hits@4={m['retrieval'].get('hits@4', 0):.3f} "
            f"cite={m['citations']['integrity_rate']:.3f} p50={m['latency_ms']['p50']:.0f}ms "
            f"$/q={m['cost']['usd_per_query']:.5f}"
        )
    return 1 if incomplete else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
