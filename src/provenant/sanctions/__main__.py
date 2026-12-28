"""Command line.

python -m provenant.sanctions fetch                      # download today's official lists
python -m provenant.sanctions screen "Sberbank"          # check one name
python -m provenant.sanctions batch customers.csv out.csv --since last.csv
python -m provenant.sanctions serve                      # web page on http://127.0.0.1:8350
python -m provenant.sanctions mcp                        # tool for AI agents
python -m provenant.sanctions verify                     # check the audit log
python -m provenant.sanctions anchor                     # timestamp the log in Bitcoin (OpenTimestamps)
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from pathlib import Path

from ..config import ROOT
from .lists import fetch
from .service import Screener, anchor, as_dict, new_since, read_text, screen_csv, verify_log

LISTS = Path(os.environ.get("SCREENING_LISTS", ROOT / "data" / "screening" / "current"))
AUDIT = Path(os.environ.get("SCREENING_AUDIT", ROOT / "artifacts" / "screening" / "audit.jsonl"))


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(
        prog="python -m provenant.sanctions",
        description=__doc__,
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = ap.add_subparsers(dest="command", required=True)
    sub.add_parser("fetch")
    one = sub.add_parser("screen")
    one.add_argument("name")
    one.add_argument("--type", default="", choices=["", "person", "organisation", "ship", "aircraft"])
    one.add_argument("--birth-year", type=int)
    one.add_argument("--country", default="")
    one.add_argument("--number", default="", help="passport, company registration or IMO number")
    many = sub.add_parser("batch")
    many.add_argument("input", type=Path)
    many.add_argument("output", type=Path)
    many.add_argument("--since", type=Path, help="an earlier output file: show only what is new")
    serve = sub.add_parser("serve")
    serve.add_argument("--port", type=int, default=8350)
    serve.add_argument("--listen", default="127.0.0.1", help="the page has no login: keep it local")
    sub.add_parser("mcp")
    sub.add_parser("verify")
    sub.add_parser("anchor")
    args = ap.parse_args(argv)

    if args.command == "fetch":
        print(json.dumps(fetch(LISTS), indent=2))
        return 0
    if args.command == "verify":
        report = verify_log(AUDIT)
        print(json.dumps(report, indent=2))
        return 0 if report["ok"] else 1
    if args.command == "anchor":
        print(f"proof: {anchor(AUDIT, AUDIT.parent / 'anchors')}")
        print("Bitcoin confirms it in a few hours. Then: ots upgrade <proof> and ots verify <proof>.")
        return 0

    if not (LISTS / "versions.json").exists() and not LISTS.is_file():
        print(f"downloading the lists to {LISTS}", file=sys.stderr)
        fetch(LISTS)
    screener = Screener(LISTS, AUDIT)
    if args.command == "screen":
        result = screener.screen(
            args.name, kind=args.type, birth_year=args.birth_year, country=args.country, number=args.number
        )
        print(json.dumps(as_dict(result), indent=2, ensure_ascii=False))
        return {"NO MATCH": 0, "NOT CHECKED": 3}.get(result.verdict, 2)
    if args.command == "batch":
        earlier = read_text(args.since) if args.since else ""  # first: --since may be the output file itself
        try:
            text, counts = screen_csv(screener, read_text(args.input))
        except ValueError as exc:
            print(f"Stopped, nothing written: {exc}", file=sys.stderr)
            return 1
        args.output.write_text(text, encoding="utf-8")
        print(json.dumps(counts))
        if args.since:
            fresh = new_since(earlier, text)
            print(f"new since {args.since.name}: {len(fresh)}")
            for row in fresh:
                print(f"  {row['name']}: {row['verdict']} {row['list']} {row['list_ref']}")
        if counts["NOT CHECKED"]:
            return 3
        return 2 if counts["STRONG MATCH"] or counts["POSSIBLE MATCH"] else 0
    if args.command == "serve":
        import uvicorn

        from .api import LOCAL_HOSTS, create_app

        hosts = LOCAL_HOSTS | set(filter(None, os.environ.get("SCREENING_HOSTS", "").split(",")))
        uvicorn.run(create_app(screener, hosts), host=args.listen, port=args.port)
        return 0
    from .mcp import build_server

    build_server(screener).run()
    return 0


if __name__ == "__main__":
    sys.exit(main())
