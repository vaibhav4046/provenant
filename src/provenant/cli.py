"""`provenant` CLI: the MCP loop for any AI that can run a shell (no MCP client, small local models, CI).

Every subcommand prints one JSON object to stdout and calls the exact same tool function the MCP server
exposes, with the Harness built by the server's own lifespan. No LLM API key is used.

Exit codes: 0 ok / PROCEED_AUTONOMOUSLY, 2 HALT_FOR_HUMAN_DECISION, 3 abstained, 1 error.
"""

from __future__ import annotations

import argparse
import asyncio
import inspect
import json
import os
import sys
from pathlib import Path
from types import SimpleNamespace
from typing import Any

OK, ERROR, HALT, ABSTAINED = 0, 1, 2, 3
OFFLINE = {"queue", "audit", "usage"}  # SQLite / audit file only: work while HydraDB is down or loading


def exit_code(out: Any) -> int:
    if not isinstance(out, dict) or "error" in out or out.get("ok") is False:
        return ERROR
    directive, status = out.get("execution_directive"), out.get("status")
    if directive == "HALT_FOR_HUMAN_DECISION" or status == "HUMAN_APPROVAL_REQUIRED":
        return HALT
    if directive == "RETURN_ABSTENTION" or status == "ABSTAINED_INSUFFICIENT_EVIDENCE":
        return ABSTAINED
    return OK


def build_parser() -> argparse.ArgumentParser:
    ap = argparse.ArgumentParser(prog="provenant", description=__doc__, formatter_class=argparse.RawTextHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    sub.add_parser("sources", help="what is connected (call first)")
    p = sub.add_parser("prepare", help="evidence packet + bundle_id for a question")
    p.add_argument("question")
    p.add_argument("--hops", type=int, default=3)
    p.add_argument("--as-of", default=None, help="ignore graph edges after this date (YYYY-MM-DD)")
    v = sub.add_parser("verify", help="check a draft's [n] citations, run governance, write the audit record")
    v.add_argument("bundle_id")
    src = v.add_mutually_exclusive_group(required=True)
    src.add_argument("--draft-file", help="file with the draft answer ('-' reads stdin)")
    src.add_argument("--draft", help="the draft answer text")
    v.add_argument("--objections", default="", help="challenger objections, each citing [n] or POL-xxx")
    for name, arg, text in (
        ("triage", "subject", "L1 adverse-media triage"),
        ("claim", "claim", "verify one claim"),
        ("screen", "name", "sanctions screening"),
    ):
        sub.add_parser(name, help=text).add_argument(arg)
    r = sub.add_parser("refine-start", help="refine loop step 1: one evidence packet + candidate briefs A-D")
    r.add_argument("question")
    r.add_argument("--k", type=int, default=2)
    rs = sub.add_parser("refine-select", help="refine loop step 2: score candidate drafts, pick the winner")
    rs.add_argument("session_id")
    rs.add_argument("--drafts-file", required=True, help='JSON file {"A": "draft", "B": "draft", ...}')
    sub.add_parser("queue", help="tickets waiting for a human decision")
    sub.add_parser("audit", help="verify the hash-chained audit trail")
    sub.add_parser("usage", help="usage and cache telemetry")
    return ap


def _draft(args: argparse.Namespace) -> str:
    if args.draft is not None:
        return args.draft
    return sys.stdin.read() if args.draft_file == "-" else Path(args.draft_file).read_text(encoding="utf-8")


def _offline_ctx() -> Any:
    from . import store

    harness = SimpleNamespace(store=store.Store(store.DB_PATH))  # the offline tools only read h.store
    return SimpleNamespace(request_context=SimpleNamespace(lifespan_context=SimpleNamespace(harness=harness)))


async def run(args: argparse.Namespace) -> dict[str, Any]:
    if args.cmd == "screen":
        try:
            import provenant.screening  # noqa: F401
        except ImportError as exc:
            return {"error": f"sanctions screening is not available in this install ({exc})"}
    os.environ.setdefault("PROVENANT_COMPARE", "0")  # the CLI has no compare command: skip the vector index
    from . import mcp_server as m

    calls = {
        "sources": lambda c: m.provenant_check_sources(c),
        "prepare": lambda c: m.provenant_prepare_evidence(args.question, c, max_hops=args.hops, as_of=args.as_of),
        "verify": lambda c: m.provenant_verify_and_commit(args.bundle_id, _draft(args), c, "cli_host", args.objections),
        "triage": lambda c: m.provenant_triage_alert(args.subject, c),
        "claim": lambda c: m.provenant_verify_claim(args.claim, c),
        "screen": lambda c: m.provenant_screen_entity(args.name, c),
        "refine-start": lambda c: m.provenant_refine_start(args.question, c, k=args.k),
        "refine-select": lambda c: m.provenant_refine_select(
            args.session_id, json.loads(Path(args.drafts_file).read_text(encoding="utf-8")), c
        ),
        "queue": lambda c: m.provenant_list_decision_queue(c),
        "audit": lambda c: m.provenant_verify_audit_trail(c),
        "usage": lambda c: m.provenant_cache_stats(c),
    }
    if args.cmd in OFFLINE:
        out = calls[args.cmd](_offline_ctx())
    else:
        async with m._lifespan(m.server) as state:
            ctx = SimpleNamespace(request_context=SimpleNamespace(lifespan_context=state))
            out = calls[args.cmd](ctx)
            out = await out if inspect.isawaitable(out) else out
    return out


def main(argv: list[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    try:
        out = asyncio.run(run(args))
    except Exception as exc:  # noqa: BLE001 - one JSON error line, secrets redacted, never a traceback
        from .harness import redact

        out = {"error": f"{type(exc).__name__}: {redact(str(exc))[:300]}"}
    print(json.dumps(out, indent=2, default=str))
    return exit_code(out)


if __name__ == "__main__":
    sys.exit(main())
