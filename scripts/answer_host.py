"""Reproducible host-mode answering runner for Claude Code (`claude -p`) or any CLI.

Answers pending prompts in `results/host/pending.jsonl` without API keys, writing
`{"key", "text"}` lines to `results/host/answers_<tag>.jsonl` so `scripts/run_eval.py`
can finalize and score them deterministically.

Examples:
  python scripts/answer_host.py --dry-run
  python scripts/answer_host.py --prepare --split dev_200 --sample 100 --seed 42 --systems provenant_hydradb --dry-run
  python scripts/answer_host.py --runner claude --claude-model haiku --limit 10
  python scripts/answer_host.py --runner cmd --cmd "my-cli --json" --score
  python scripts/answer_host.py --compare-fp 37c367153448aba1 --baseline-fp 8f1dd99bc88a7848 --split dev_200
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import re
import subprocess
import sys
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from provenant.config import get_settings, seed_everything  # noqa: E402
from provenant.dataset import load_corpus, load_gold, load_split  # noqa: E402
from provenant.evaluator import aggregate, compare, score_one  # noqa: E402
from provenant.systems import SystemAnswer  # noqa: E402

_ANSWER_LINE = re.compile(r"^\s*answer\s*:", re.IGNORECASE | re.MULTILINE)
_EVIDENCE_LINE = re.compile(r"^\s*evidence\s*:", re.IGNORECASE | re.MULTILINE)


def load_answered_keys(host_dir: Path) -> set[str]:
    done: set[str] = set()
    for path in sorted(host_dir.glob("answers*.jsonl")):
        for line in path.read_text(encoding="utf-8").splitlines():
            if not line.strip():
                continue
            try:
                done.add(str(json.loads(line)["key"]))
            except (ValueError, KeyError, TypeError):
                continue
    return done


def load_pending(host_dir: Path, answered: set[str], *, force: bool = False) -> list[dict[str, Any]]:
    pending_path = host_dir / "pending.jsonl"
    if not pending_path.exists():
        return []
    rows: list[dict[str, Any]] = []
    seen: set[str] = set()
    for line in pending_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        row = json.loads(line)
        key = str(row["key"])
        if key in seen or (not force and key in answered):
            continue
        seen.add(key)
        rows.append(row)
    return rows


def normalize_response(text: str) -> str:
    clean = text.strip()
    if not clean:
        return clean
    if _ANSWER_LINE.search(clean) and _EVIDENCE_LINE.search(clean):
        return clean
    if _ANSWER_LINE.search(clean):
        return f"{clean}\nEvidence: none"
    lines = [ln.strip() for ln in clean.splitlines() if ln.strip()]
    first = lines[0] if lines else clean
    rest = " ".join(lines[1:]) if len(lines) > 1 else "none"
    return f"Answer: {first}\nEvidence: {rest}"


def _split_messages(messages: list[dict[str, str]]) -> tuple[str, str]:
    sys_parts = [m["content"] for m in messages if m.get("role") == "system"]
    user_parts = [
        f"{m['role'].upper()}: {m['content']}" if m.get("role") != "user" else m["content"]
        for m in messages
        if m.get("role") != "system"
    ]
    return "\n\n".join(sys_parts), "\n\n".join(user_parts)


async def _run_claude(row: dict[str, Any], claude_bin: str, model: str) -> str:
    sys_prompt, user_prompt = _split_messages(row["messages"])
    cmd = [
        claude_bin,
        "-p",
        "--model",
        model,
        "--output-format",
        "text",
        "--no-session-persistence",
        "--tools",
        "",
    ]
    if sys_prompt:
        cmd += ["--system-prompt", sys_prompt]
    proc = await asyncio.create_subprocess_exec(
        *cmd,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    out_b, err_b = await proc.communicate(user_prompt.encode("utf-8"))
    if proc.returncode != 0:
        raise RuntimeError(f"claude exited {proc.returncode}: {err_b.decode('utf-8', 'replace')[:300]}")
    return normalize_response(out_b.decode("utf-8", "replace"))


async def _run_cmd(row: dict[str, Any], cmd_str: str) -> str:
    proc = await asyncio.create_subprocess_shell(
        cmd_str,
        stdin=asyncio.subprocess.PIPE,
        stdout=asyncio.subprocess.PIPE,
        stderr=asyncio.subprocess.PIPE,
    )
    payload = json.dumps(row, ensure_ascii=False).encode("utf-8")
    out_b, err_b = await proc.communicate(payload)
    if proc.returncode != 0:
        raise RuntimeError(f"runner cmd exited {proc.returncode}: {err_b.decode('utf-8', 'replace')[:300]}")
    return normalize_response(out_b.decode("utf-8", "replace"))


async def answer_prompts(
    rows: list[dict[str, Any]],
    *,
    runner: str,
    out_path: Path,
    claude_bin: str,
    claude_model: str,
    cmd_str: str,
    concurrency: int,
) -> int:
    out_path.parent.mkdir(parents=True, exist_ok=True)
    sem = asyncio.Semaphore(max(1, concurrency))
    lock = asyncio.Lock()
    done = 0

    async def one(row: dict[str, Any]) -> None:
        nonlocal done
        async with sem:
            text = (
                await _run_claude(row, claude_bin, claude_model)
                if runner == "claude"
                else await _run_cmd(row, cmd_str)
            )
        if not text:
            raise RuntimeError(f"empty response for key {row['key']}")
        async with lock:
            with out_path.open("a", encoding="utf-8") as f:
                f.write(json.dumps({"key": row["key"], "text": text}, ensure_ascii=False) + "\n")
                f.flush()
            done += 1
            if done % 10 == 0 or done == len(rows):
                print(f"answered {done}/{len(rows)} -> {out_path}", flush=True)

    await asyncio.gather(*(one(r) for r in rows))
    return done


def _eval_cmd(args: argparse.Namespace) -> list[str]:
    cmd = [
        sys.executable,
        str(ROOT / "scripts" / "run_eval.py"),
        "--split",
        args.split,
        "--systems",
        args.systems,
    ]
    if args.sample:
        cmd += ["--sample", str(args.sample), "--seed", str(args.seed)]
    if args.reuse_retrieval_from:
        cmd += ["--reuse-retrieval-from", args.reuse_retrieval_from]
    return cmd


def _host_env(args: argparse.Namespace) -> dict[str, str]:
    env = dict(os.environ)
    env.setdefault("LLM_MODEL", args.host_model)
    env.setdefault("LLM_LANES", f"host={args.host_model},free=1")
    env.setdefault("PRICE_INPUT_PER_MTOK", "0.10")
    env.setdefault("PRICE_OUTPUT_PER_MTOK", "0.50")
    return env


def compare_runs(system: str, split_name: str, baseline_fp: str, candidate_fp: str) -> dict[str, Any]:
    settings = get_settings()
    gold = load_gold()
    gold_by = {g.qid: g for g in gold}
    split_qids = {g.qid for g in load_split(split_name, gold)}
    url_of = {a.doc_id: a.url for a in load_corpus()}
    run_path = settings.results_dir / "runs" / f"{system}.jsonl"
    by_fp: dict[str, dict[str, SystemAnswer]] = {baseline_fp: {}, candidate_fp: {}}
    for line in run_path.read_text(encoding="utf-8").splitlines():
        if not line.strip():
            continue
        d = json.loads(line)
        fp = d.get("fingerprint")
        if fp in by_fp and d.get("qid") in split_qids:
            by_fp[fp][d["qid"]] = SystemAnswer.model_validate(d["answer"])
    common_qids = sorted(set(by_fp[baseline_fp]) & set(by_fp[candidate_fp]))
    rows_base = [score_one(by_fp[baseline_fp][q], gold_by[q], url_of) | {"system": baseline_fp} for q in common_qids]
    rows_cand = [score_one(by_fp[candidate_fp][q], gold_by[q], url_of) | {"system": candidate_fp} for q in common_qids]
    return {
        "system": system,
        "split": split_name,
        "paired_n": len(common_qids),
        "baseline": aggregate(rows_base),
        "candidate": aggregate(rows_cand),
        "paired_bootstrap": compare({baseline_fp: rows_base, candidate_fp: rows_cand}, candidate_fp),
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    ap.add_argument("--split", default="dev_200")
    ap.add_argument("--sample", type=int, default=None)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--systems", default="provenant_hydradb")
    ap.add_argument("--host-model", default="host/claude-haiku-5-5")
    ap.add_argument("--reuse-retrieval-from", default=None)
    ap.add_argument("--prepare", action="store_true", help="run run_eval.py first to queue pending prompts")
    ap.add_argument("--score", action="store_true", help="run run_eval.py afterwards to finalize and score")
    ap.add_argument("--runner", choices=("claude", "cmd", "dry-run"), default="claude")
    ap.add_argument("--claude-bin", default="claude")
    ap.add_argument("--claude-model", default="haiku")
    ap.add_argument("--cmd", default="", help="shell command reading prompt JSON from stdin (for --runner cmd)")
    ap.add_argument("--out", type=Path, default=None, help="output answers jsonl path")
    ap.add_argument("--limit", type=int, default=None)
    ap.add_argument("--concurrency", type=int, default=2)
    ap.add_argument("--force", action="store_true", help="re-answer keys already in results/host/answers*.jsonl")
    ap.add_argument("--dry-run", action="store_true", help="alias for --runner dry-run")
    ap.add_argument("--baseline-fp", default=None, help="baseline fingerprint in results/runs/<system>.jsonl")
    ap.add_argument("--compare-fp", default=None, help="candidate fingerprint in results/runs/<system>.jsonl")
    args = ap.parse_args()

    seed_everything()
    settings = get_settings()
    host_dir = settings.results_dir / "host"
    runner = "dry-run" if args.dry_run else args.runner

    if args.baseline_fp and args.compare_fp:
        sys_name = args.systems.split(",")[0].strip()
        print(json.dumps(compare_runs(sys_name, args.split, args.baseline_fp, args.compare_fp), indent=2))
        return 0

    if args.prepare:
        subprocess.run(_eval_cmd(args), cwd=ROOT, env=_host_env(args), check=False)

    answered = load_answered_keys(host_dir)
    rows = load_pending(host_dir, answered, force=args.force)
    if args.limit is not None:
        rows = rows[: args.limit]

    if runner == "dry-run":
        print(
            json.dumps(
                {
                    "host_dir": str(host_dir),
                    "already_answered_keys": len(answered),
                    "pending_to_answer": len(rows),
                    "sample_key": rows[0]["key"] if rows else None,
                },
                indent=2,
            )
        )
        return 0

    if runner == "cmd" and not args.cmd.strip():
        print("--cmd is required with --runner cmd", file=sys.stderr)
        return 2

    out_path = args.out or (host_dir / "answers_rerun.jsonl")
    if rows:
        asyncio.run(
            answer_prompts(
                rows,
                runner=runner,
                out_path=out_path,
                claude_bin=args.claude_bin,
                claude_model=args.claude_model,
                cmd_str=args.cmd,
                concurrency=args.concurrency,
            )
        )
    else:
        print("0 unanswered prompts in pending.jsonl")

    if args.score:
        proc = subprocess.run(_eval_cmd(args), cwd=ROOT, env=_host_env(args))
        return proc.returncode
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
