"""Send one committed comparison run to a local Langfuse: a trace for each answer, with its scores.

    bash scripts/langfuse_up.sh
    python scripts/langfuse_export.py                # sends, then reads the score count back
    python scripts/langfuse_export.py --dry-run      # builds everything, sends nothing

Traces go by OpenTelemetry (OTLP/HTTP, JSON) and scores by the public API, so no Langfuse SDK is needed.
The ids come from the run, system and question, so a second export writes the same traces again, not new ones.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
import time
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import httpx

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
sys.path.insert(0, str(ROOT / "scripts"))

from agent_compare import RUN_DIR, SYSTEMS, load_runs  # noqa: E402
from run_eval import stratified_sample  # noqa: E402

from provenant.dataset import load_corpus, load_gold, load_split  # noqa: E402
from provenant.evaluator import score_one  # noqa: E402

HOST = "http://127.0.0.1:3000"
ENV_FILE = ROOT / ".local" / "langfuse" / ".env"
SCORES = (("correct_lenient", "official"), ("correct_strict", "em"), ("citation_resolves", "citation_resolve"))


def hex_id(length: int, *parts: str) -> str:
    return hashlib.sha256("\x00".join(parts).encode()).hexdigest()[:length]


def attribute(key: str, value: Any) -> dict[str, Any]:
    kind = "intValue" if isinstance(value, int) else "stringValue"
    return {"key": key, "value": {kind: value}}


def build(folder: Path, start_ns: int) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(OpenTelemetry spans, scores) for every answer of the run."""
    run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    gold = {g.qid: g for g in load_gold()}
    split = load_split(run["split"], load_gold())
    qids = [g.qid for g in stratified_sample(split, run["sample"], run["seed"])]
    runs = load_runs(folder / "runs", qids)
    url_of = {a.doc_id: a.url for a in load_corpus()}
    spans, scores = [], []
    for system in SYSTEMS:
        for qid in qids:
            answer = runs[system][qid]
            row = score_one(answer, gold[qid], url_of)
            trace = hex_id(32, folder.name, system, qid)
            spans.append(
                {
                    "traceId": trace,
                    "spanId": hex_id(16, folder.name, system, qid),
                    "name": system,
                    "kind": 1,
                    "startTimeUnixNano": str(start_ns),
                    "endTimeUnixNano": str(start_ns + int(answer.latency_ms * 1e6)),
                    "attributes": [
                        attribute("langfuse.trace.name", system),
                        attribute("langfuse.session.id", folder.name),
                        attribute("langfuse.observation.type", "generation"),
                        attribute("langfuse.observation.model.name", run["model"]),
                        attribute("langfuse.observation.input", gold[qid].query),
                        attribute("langfuse.observation.output", answer.response),
                        attribute("langfuse.trace.metadata.qid", qid),
                        attribute("langfuse.trace.metadata.gold", gold[qid].answer),
                        attribute("gen_ai.usage.input_tokens", answer.usage.prompt_tokens),
                        attribute("gen_ai.usage.output_tokens", answer.usage.completion_tokens),
                    ],
                }
            )
            for name, key in SCORES:
                if key in row:  # no citation score for an answer that abstained
                    scores.append(
                        {
                            "id": hex_id(32, folder.name, system, qid, name),
                            "traceId": trace,
                            "name": name,
                            "value": int(bool(row[key])),
                            "dataType": "BOOLEAN",
                        }
                    )
    return spans, scores


def keys() -> tuple[str, str]:
    values = dict(
        line.split("=", 1) for line in ENV_FILE.read_text(encoding="utf-8").splitlines() if "=" in line
    ) if ENV_FILE.exists() else {}  # fmt: skip
    public = os.environ.get("LANGFUSE_PUBLIC_KEY") or values.get("LANGFUSE_INIT_PROJECT_PUBLIC_KEY")
    secret = os.environ.get("LANGFUSE_SECRET_KEY") or values.get("LANGFUSE_INIT_PROJECT_SECRET_KEY")
    if not public or not secret:
        raise SystemExit("no Langfuse keys: run bash scripts/langfuse_up.sh first")
    return public, secret


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--dir", type=Path, default=RUN_DIR)
    ap.add_argument("--host", default=HOST)
    ap.add_argument("--dry-run", action="store_true")
    ap.add_argument("--allow-remote", action="store_true", help="send to a Langfuse that is not on this machine")
    args = ap.parse_args()
    if urlsplit(args.host).hostname not in {"127.0.0.1", "localhost", "::1"} and not args.allow_remote:
        print("Stopped: the host is not on this machine. Use --allow-remote if that is what you want.", file=sys.stderr)
        return 2
    spans, scores = build(args.dir, time.time_ns())
    print(f"{len(spans)} traces and {len(scores)} scores from {args.dir.name}")
    if args.dry_run:
        return 0
    public, secret = keys()
    auth = "Basic " + base64.b64encode(f"{public}:{secret}".encode()).decode()
    with httpx.Client(base_url=args.host, headers={"Authorization": auth}, timeout=120) as client:
        for i in range(0, len(spans), 50):
            body = {"resourceSpans": [{"scopeSpans": [{"scope": {"name": "provenant"}, "spans": spans[i : i + 50]}]}]}
            client.post("/api/public/otel/v1/traces", json=body).raise_for_status()
        for score in scores:
            client.post("/api/public/scores", json=score).raise_for_status()
        # Langfuse writes in the background: wait until it can give the scores back.
        for _ in range(60):
            reply = client.get("/api/public/v2/scores", params={"limit": 1})
            reply.raise_for_status()
            stored = reply.json()["meta"]["totalItems"]
            if stored >= len(scores):
                break
            time.sleep(3)
    print(f"Langfuse holds {stored} scores")
    return 0 if stored >= len(scores) else 1


if __name__ == "__main__":
    sys.exit(main())
