"""A report with sources over your own notes, from a local model. Your notes stay on your machine.

    python scripts/brief.py --notes ~/notes --questions questions.txt --out brief.md

questions.txt: one question on each line. Lines that start with # are skipped.
Needs a local OpenAI-compatible model server (default http://127.0.0.1:8080/v1, see scripts/agent_eval.sh for
the pinned llama.cpp command) and the local embedding model (bash scripts/setup_ml.sh).
If the run stops, start the same command again: finished questions are not asked again.
"""

from __future__ import annotations

import argparse
import asyncio
import os
import sys
from pathlib import Path
from urllib.parse import urlsplit

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

LOCAL_DEFAULTS = {
    "LLM_PROVIDER": "openai",
    "LLM_MODEL": "qwen2.5-1.5b-instruct",
    "LLM_API_BASE": "http://127.0.0.1:8080/v1",
    "OPENAI_API_KEY": "local-server-no-key",
    "PRICE_INPUT_PER_MTOK": "0",
    "PRICE_OUTPUT_PER_MTOK": "0",
    "EMBEDDING_MODEL": "local:BAAI/bge-small-en-v1.5",
    "LLM_TIMEOUT_S": "1800",
}


def is_local(url: str) -> bool:
    return urlsplit(url).hostname in {"127.0.0.1", "localhost", "::1"}


def keep_local_off_the_proxy() -> None:
    """HTTP libraries send even 127.0.0.1 to HTTP_PROXY unless NO_PROXY lists it. Then note text leaves."""
    for name in ("NO_PROXY", "no_proxy"):
        hosts = [h for h in os.environ.get(name, "").split(",") if h]
        os.environ[name] = ",".join(dict.fromkeys([*hosts, "127.0.0.1", "localhost", "::1"]))


def keep_traces_local() -> None:
    """LangGraph uploads its state, note text included, when tracing is on. Set before the agent and `.env` are loaded."""
    for name in ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2"):
        os.environ[name] = "false"


def leaves_machine(lane_bases: list[str], embedding_model: str) -> bool:
    """True when note text could reach another machine. LLM_LANES replaces LLM_API_BASE, so every lane counts.
    A lane with no base uses the provider's public address."""
    return not all(is_local(base) for base in lane_bases) or not embedding_model.startswith("local:")


async def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--notes", type=Path, required=True)
    ap.add_argument("--questions", type=Path, required=True)
    ap.add_argument("--out", type=Path, default=Path("brief.md"))
    ap.add_argument("--plain", action="store_true", help="one search and one model call per question, no agent")
    ap.add_argument(
        "--allow-remote", action="store_true", help="let note text go to a model server that is not on this machine"
    )
    args = ap.parse_args(argv)
    for name, value in LOCAL_DEFAULTS.items():
        os.environ.setdefault(name, value)
    keep_local_off_the_proxy()  # before any HTTP client is made
    if not args.allow_remote:
        keep_traces_local()

    from provenant.agent import AgentSystem
    from provenant.baselines.vector_rag import VectorRAG
    from provenant.config import get_settings, seed_everything
    from provenant.generator import Generator
    from provenant.llm import Embedder, LLMClient
    from provenant.notes import MemoryIndex, answer_all, load_notes, report, state_key

    seed_everything()
    s = get_settings()
    client = LLMClient(s)  # makes no network call; it reads the lanes that the requests will use
    if leaves_machine([lane.base for lane in client.lanes], s.embedding_model) and not args.allow_remote:
        print(
            "Stopped: LLM_API_BASE, LLM_LANES or EMBEDDING_MODEL would send your notes off this machine. "
            "Use --allow-remote if that is what you want.",
            file=sys.stderr,
        )
        return 2
    lines = args.questions.read_text(encoding="utf-8").splitlines()
    questions = [q for line in lines if (q := line.strip())[:1] not in ("", "#")]
    embedder = Embedder(s)
    chunks = load_notes(args.notes)
    index = await MemoryIndex.build(chunks, embedder)
    generator = Generator(client)
    system = (VectorRAG if args.plain else AgentSystem)(index, embedder, generator)  # type: ignore[arg-type]
    config = system.config() if isinstance(system, AgentSystem) else {"k": system.k}
    print(f"{len(chunks)} note chunks, {len(questions)} questions, model server {client.lanes[0].base}")
    answers = await answer_all(
        system,
        questions,
        args.out.with_suffix(args.out.suffix + ".state.jsonl"),
        state_key(chunks, system, config),
        lambda i, n, reused: print(f"  {i}/{n}{' (saved)' if reused else ''}", flush=True),
    )
    args.out.write_text(report(questions, answers), encoding="utf-8")
    failed = sum(1 for a in answers if a.error)
    print(f"report -> {args.out}" + (f" ({failed} failed: run again)" if failed else ""))
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
