"""Evaluation gate: run the two pgvector systems on a fixed question set and fail on a regression.

CI has no model and no GPU, so the gate REPLAYS what a real local model and embedding model produced:
  gate/cassette.json   one recorded completion per exact prompt
  gate/vectors.npz     recorded embeddings (float16) of the gate corpus and of every query
  gate/baseline.json   the accepted metrics, and the models that produced the recordings
Retrieval (pgvector), prompt building, the agent graph, parsing, citation checks and scoring run for real.
A changed prompt or a changed context has no recording: the gate fails and asks for a new recording.

    python scripts/eval_gate.py                       # replay, exit 1 on a regression
    python scripts/eval_gate.py --negative-control    # inject a retrieval bug: this MUST fail
    python scripts/eval_gate.py --check-embedder      # run the real embedding model against its recordings
    python scripts/eval_gate.py --record              # needs the local model server and the embedding model

The replay cannot see a change in the embedding code, so CI also runs --check-embedder (needs the small
embedding model, not the language model).
"""

from __future__ import annotations

import argparse
import asyncio
import hashlib
import json
import os
import platform
import random
import sys
import tempfile
from pathlib import Path
from typing import Any

import numpy as np

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from run_eval import stratified_sample  # noqa: E402

from provenant.agent import AgentSystem  # noqa: E402
from provenant.baselines.index import make_chunks  # noqa: E402
from provenant.baselines.vector_rag import VectorRAG  # noqa: E402
from provenant.config import ROOT, get_settings, seed_everything  # noqa: E402
from provenant.cost_tracker import Price  # noqa: E402
from provenant.dataset import load_corpus, load_gold, load_split  # noqa: E402
from provenant.evaluator import aggregate, score_one  # noqa: E402
from provenant.factory import PG_DSN_DEFAULT  # noqa: E402
from provenant.generator import Generator  # noqa: E402
from provenant.llm import Completion, Embedder, LLMClient  # noqa: E402
from provenant.pgindex import PgVectorIndex  # noqa: E402

GATE = ROOT / "gate"
QUESTIONS = 40  # the golden set
DISTRACTOR_DOCS = 40
TABLE = "gate_chunks"
CHECKED = ("official", "em", "hits@4", "hits@10", "citation_integrity")
TOLERANCE = 1e-9  # replay is deterministic, so any drop is a real change


def key_of(*parts: Any) -> str:
    return hashlib.sha256(json.dumps(parts, sort_keys=True).encode()).hexdigest()[:24]


class Cassette:
    """Stands where LLMClient stands. Replays by exact prompt; records when `live` is given."""

    price = Price(0.0, 0.0)

    def __init__(self, data: dict[str, Any], contract: dict[str, Any], live: LLMClient | None = None) -> None:
        self.data, self.contract, self.live = data, contract, live
        self.used: dict[str, Any] = {}
        self.misses = 0

    def generation_contract(self) -> dict[str, Any]:
        return self.contract

    async def complete(
        self, messages: list[dict[str, str]], *, purpose: str, max_tokens: int | None = None
    ) -> Completion:
        key = key_of(messages, max_tokens)
        row = self.data.get(key)
        if row is None and self.live is not None:
            c = await self.live.complete(messages, purpose=purpose, max_tokens=max_tokens)
            row = {"text": c.text, "pt": c.prompt_tokens, "ct": c.completion_tokens}
        if row is None:
            self.misses += 1
            row = {"text": "Answer: CASSETTE_MISS\nEvidence: none", "pt": 0, "ct": 0}
        else:
            self.data[key] = self.used[key] = row
        return Completion(row["text"], row["pt"], row["ct"], 0.0, 0.0, True)


class Vectors:
    """Stands where Embedder stands: recorded vectors by text hash."""

    def __init__(self, data: dict[str, np.ndarray], live: Embedder | None = None) -> None:
        self.data, self.live = data, live
        self.used: dict[str, np.ndarray] = {}
        self.misses = 0

    async def embed(self, texts: list[str], *, purpose: str) -> np.ndarray:
        missing = [t for t in texts if key_of(t) not in self.data]
        if missing and self.live is not None:
            for t, v in zip(missing, await self.live.embed(missing, purpose=purpose), strict=True):
                self.data[key_of(t)] = v.astype("float16")
        out = []
        for t in texts:
            k = key_of(t)
            if k in self.data:
                self.used[k] = self.data[k]
                out.append(self.data[k])
            else:
                self.misses += 1
                out.append(np.zeros_like(next(iter(self.data.values()))))
        return np.stack(out).astype("float32")


class BrokenIndex:
    """The negative control: the three best hits are lost."""

    def __init__(self, inner: PgVectorIndex) -> None:
        self.inner = inner

    def search(self, qvec: np.ndarray, k: int) -> list:  # type: ignore[type-arg]
        return self.inner.search(qvec, k + 3)[3:]


SAMPLE_EVERY = 7  # every 7th chunk, and every question: enough to see a change, seconds on a CPU
MIN_COSINE = 0.999  # the recordings are float16, so exact equality is not possible


def drifted(now: np.ndarray, recorded: list[np.ndarray]) -> int:
    """How many vectors no longer match their recording."""
    old = np.stack(recorded).astype("float32")
    if now.shape != old.shape:  # another vector size: nothing matches
        return len(recorded)
    cosine = (now * old).sum(axis=1) / (np.linalg.norm(now, axis=1) * np.linalg.norm(old, axis=1) + 1e-12)
    return int((cosine < MIN_COSINE).sum())


async def check_embedder() -> int:
    """Embed a sample of the gate texts with the code and model as they are now, without any cache."""
    meta = json.loads((GATE / "baseline.json").read_text(encoding="utf-8"))["meta"]
    os.environ["ARTIFACTS_DIR"] = tempfile.mkdtemp(prefix="no-embedding-cache-")
    os.environ["EMBEDDING_MODEL"] = meta["embedding_model"]
    get_settings.cache_clear()
    questions, chunks = gate_set()
    texts = [c.text for c in chunks][::SAMPLE_EVERY] + [g.query for g in questions]
    with np.load(GATE / "vectors.npz") as z:
        pairs = [(t, z[key_of(t)]) for t in texts if key_of(t) in z.files]
    if len(pairs) < len(texts):
        print(f"GATE FAIL: {len(texts) - len(pairs)} sample texts have no recording (corpus or chunking changed)")
        return 1
    now = await Embedder().embed([t for t, _ in pairs], purpose="query_embedding")
    bad = drifted(now, [v for _, v in pairs])
    print(f"{len(pairs)} texts embedded with {meta['embedding_model']}: {bad} differ from the recording")
    print("GATE FAIL" if bad else "GATE PASS")
    return 1 if bad else 0


def setting_changes(current: dict[str, Any], recorded: dict[str, Any]) -> list[str]:
    """The replay key is the prompt, so it cannot see these. A recording is only valid with the same settings."""
    return [
        f"generation setting {name} changed: {recorded.get(name)} -> {value} (record again)"
        for name, value in current.items()
        if recorded.get(name) != value
    ]


def case_diff(cases: dict[str, dict[str, bool]], baseline: dict[str, dict[str, bool]]) -> list[str]:
    """One line for each golden case that changed between pass and fail."""
    words = {True: "pass", False: "fail"}
    return [
        f"{system} {qid}: {words[was]} -> {words[now]}"
        for system, rows in baseline.items()
        for qid, was in sorted(rows.items())
        if (now := cases.get(system, {}).get(qid)) is not None and now != was
    ]


def summary_markdown(metrics: dict[str, Any], diff: list[str], failed: list[str]) -> str:
    """The page that GitHub Actions shows on the run and on the pull request checks."""
    names = list(metrics)
    lines = [f"## Evaluation gate: {'FAIL' if failed else 'PASS'}", "", "| Metric | " + " | ".join(names) + " |"]
    lines.append("|---" * (len(names) + 1) + "|")
    lines += [f"| {m} | " + " | ".join(f"{metrics[n][m]:.4f}" for n in names) + " |" for m in CHECKED]
    lines += ["", f"Golden cases that changed: {len(diff)}", *[f"- {line}" for line in diff]]
    lines += ["", *[f"- REGRESSION {line}" for line in failed]]
    return "\n".join(lines) + "\n"


def gate_set() -> tuple[list, list]:  # type: ignore[type-arg]
    """Fixed questions from dev_200 and a fixed corpus: their evidence articles plus seeded distractors."""
    questions = stratified_sample(load_split("dev_200", load_gold()), QUESTIONS, 42)
    corpus = load_corpus()
    wanted = {e.url for g in questions for e in g.evidence}
    others = sorted((a for a in corpus if a.url not in wanted), key=lambda a: a.doc_id)
    extra = {a.url for a in random.Random(42).sample(others, DISTRACTOR_DOCS)}
    return questions, make_chunks([a for a in corpus if a.url in wanted | extra])


def regressions(candidate: dict[str, Any], baseline: dict[str, Any]) -> list[str]:
    """One line for each metric that is lower than the baseline, and for each missing system."""
    out = []
    for system, base in baseline.items():
        got = candidate.get(system)
        if got is None:
            out.append(f"{system}: not measured")
            continue
        out += [
            f"{system}: {m} {base[m]:.4f} -> {got[m]:.4f}" for m in CHECKED if got[m] < base[m] - TOLERANCE
        ]
    return out


async def run_gate(record: bool, broken: bool, dsn: str) -> tuple[dict[str, Any], Cassette, Vectors, dict[str, Any]]:
    questions, chunks = gate_set()
    base_path, tape_path, vec_path = GATE / "baseline.json", GATE / "cassette.json", GATE / "vectors.npz"
    if record:
        live = LLMClient()
        embedder = Embedder()
        meta = {
            "contract": live.generation_contract(),
            "embedding_model": embedder.model,
            "recorded_on": os.environ.get("RUN_MACHINE") or f"{platform.system()} {platform.machine()}",
        }
        tape = Cassette({}, meta["contract"], live)
        vectors = Vectors({}, embedder)
    else:
        meta = json.loads(base_path.read_text(encoding="utf-8"))["meta"]
        tape = Cassette(json.loads(tape_path.read_text(encoding="utf-8")), meta["contract"])
        with np.load(vec_path) as z:
            vectors = Vectors({k: z[k] for k in z.files})
    index = PgVectorIndex(dsn, TABLE)
    index.build(chunks, await vectors.embed([c.text for c in chunks], purpose="index_embedding"))
    used_index: Any = BrokenIndex(index) if broken else index
    generator = Generator(tape)  # type: ignore[arg-type]
    rag = VectorRAG(used_index, vectors, generator)  # type: ignore[arg-type]
    rag.name = "pgvector_rag"
    systems = {"pgvector_rag": rag, "langgraph_agent": AgentSystem(used_index, vectors, generator)}  # type: ignore[arg-type]
    url_of = {a.doc_id: a.url for a in load_corpus()}
    metrics = {}
    cases: dict[str, dict[str, bool]] = {}
    for name, system in systems.items():
        rows = [score_one(await system.answer(g.question()), g, url_of) for g in questions]
        agg = aggregate(rows)
        cases[name] = {g.qid: bool(r["official"]) for g, r in zip(questions, rows, strict=True)}
        metrics[name] = {
            "official": agg["official"],
            "em": agg["em"],
            "hits@4": agg["retrieval"]["hits@4"],
            "hits@10": agg["retrieval"]["hits@10"],
            "citation_integrity": agg["citations"]["integrity_rate"],
        }
    index.close()
    meta |= {"questions": len(questions), "chunks": len(chunks)}
    return metrics, tape, vectors, meta | {"cases": cases}


async def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--record", action="store_true")
    ap.add_argument("--negative-control", action="store_true")
    ap.add_argument("--check-embedder", action="store_true")
    args = ap.parse_args()
    if args.check_embedder:
        return await check_embedder()
    if args.record and args.negative_control:
        ap.error("--record and --negative-control cannot be used together")
    seed_everything()
    get_settings()
    dsn = os.environ.get("PROVENANT_PG_DSN", PG_DSN_DEFAULT)
    metrics, tape, vectors, meta = await run_gate(args.record, args.negative_control, dsn)
    cases = meta.pop("cases")
    print(json.dumps(metrics, indent=2))
    if args.record:
        GATE.mkdir(exist_ok=True)
        (GATE / "cassette.json").write_text(json.dumps(tape.used, indent=1, sort_keys=True) + "\n", encoding="utf-8")
        np.savez_compressed(GATE / "vectors.npz", **vectors.used)
        payload = {"meta": meta, "metrics": metrics, "cases": cases}
        (GATE / "baseline.json").write_text(json.dumps(payload, indent=2) + "\n", encoding="utf-8")
        print(f"recorded {len(tape.used)} completions and {len(vectors.used)} vectors in {GATE}")
        return 0
    baseline = json.loads((GATE / "baseline.json").read_text(encoding="utf-8"))
    failed = regressions(metrics, baseline["metrics"])
    diff = case_diff(cases, baseline["cases"])
    print(f"golden cases that changed: {len(diff)}")
    for line in diff:
        print(f"  {line}")
    settings = get_settings()
    now = {"temperature": settings.gen_temperature, "max_tokens": settings.gen_max_tokens}
    failed += setting_changes(now, baseline["meta"]["contract"])
    if tape.misses:
        failed.append(f"{tape.misses} prompts have no recorded answer (prompt or retrieval changed)")
    if vectors.misses:
        failed.append(f"{vectors.misses} texts have no recorded vector (corpus or query changed)")
    for line in failed:
        print(f"REGRESSION {line}")
    print("GATE FAIL" if failed else "GATE PASS")
    if (page := os.environ.get("GITHUB_STEP_SUMMARY")) and not args.negative_control:
        with open(page, "a", encoding="utf-8") as f:
            f.write(summary_markdown(metrics, diff, failed))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
