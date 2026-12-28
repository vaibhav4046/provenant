"""Send one committed comparison run to a local Langfuse: a trace for each answer, with its scores.

    bash scripts/langfuse_up.sh
    python scripts/langfuse_export.py                # sends, then reads the score count back
    python scripts/langfuse_export.py --dry-run      # builds everything, sends nothing

Traces go by OpenTelemetry (OTLP/HTTP, JSON) and scores by the public API, so no Langfuse SDK is needed.
The ids come from the run, system and question. Langfuse 4 only appends, so the script first asks which ids it
already holds and sends only the others. The start time in Langfuse is the run date, not the time of the answer.
"""

from __future__ import annotations

import argparse
import base64
import hashlib
import json
import os
import sys
import time
from datetime import UTC, datetime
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


def missing(records: list[dict[str, Any]], key: str, stored: set[str]) -> list[dict[str, Any]]:
    return [r for r in records if r[key] not in stored]


def run_start_ns(date: str) -> int:
    """Midnight UTC of the run date. Langfuse keeps two records with one id if their start times differ."""
    return int(datetime.fromisoformat(date).replace(tzinfo=UTC).timestamp()) * 1_000_000_000


def build(folder: Path) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
    """(OpenTelemetry spans, scores) for every answer of the run."""
    run = json.loads((folder / "run.json").read_text(encoding="utf-8"))
    start_ns = run_start_ns(run["date"])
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


def stored_ids(client: httpx.Client, path: str) -> set[str]:
    """Every id behind a read endpoint of Langfuse 4, page by page (it uses a cursor)."""
    ids: set[str] = set()
    cursor = None
    while True:
        params: dict[str, Any] = {"limit": 100} | ({"cursor": cursor} if cursor else {})
        reply = client.get(path, params=params)
        reply.raise_for_status()
        body = reply.json()
        ids |= {row["id"] for row in body["data"]}
        cursor = body["meta"].get("cursor")
        if not cursor or not body["data"]:
            return ids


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
    spans, scores = build(args.dir)
    print(f"{len(spans)} traces and {len(scores)} scores from {args.dir.name}")
    if args.dry_run:
        return 0
    public, secret = keys()
    auth = "Basic " + base64.b64encode(f"{public}:{secret}".encode()).decode()
    # trust_env=False: a proxy setting must not carry this traffic or its key anywhere else.
    with httpx.Client(base_url=args.host, headers={"Authorization": auth}, timeout=120, trust_env=False) as client:
        have_spans = stored_ids(client, "/api/public/v2/observations")
        have_scores = stored_ids(client, "/api/public/v3/scores")
        new_spans, new_scores = missing(spans, "spanId", have_spans), missing(scores, "id", have_scores)
        print(f"sending {len(new_spans)} traces and {len(new_scores)} scores that are not there yet")
        for i in range(0, len(new_spans), 50):
            part = new_spans[i : i + 50]
            body = {"resourceSpans": [{"scopeSpans": [{"scope": {"name": "provenant"}, "spans": part}]}]}
            client.post("/api/public/otel/v1/traces", json=body).raise_for_status()
        for score in new_scores:
            client.post("/api/public/scores", json=score).raise_for_status()
        # Langfuse writes in the background: wait until it can give every score back.
        wanted = {score["id"] for score in scores}
        for _ in range(60):
            found = wanted & stored_ids(client, "/api/public/v3/scores")
            if found == wanted:
                break
            time.sleep(3)
    stored = len(found)
    print(f"Langfuse gives back {stored} of {len(scores)} scores")
    return 0 if stored == len(scores) else 1


if __name__ == "__main__":
    sys.exit(main())
