"""Call one Provenant MCP tool on a running HTTP server and print its JSON result. No API key.

  provenant-mcp --http --port 8765                                   # once, keeps the graph and caches warm
  python scripts/mcp_call.py provenant_prepare_evidence '{"question": "Who leads OpenAI now?"}'
  python scripts/mcp_call.py provenant_verify_and_commit --args-file draft.json

Exit codes match the CLI: 0 proceed, 2 halt for a human, 3 abstained, 1 error.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

from mcp.client.session import ClientSession
from mcp.client.streamable_http import streamable_http_client

URL = os.environ.get("PROVENANT_MCP_URL", "http://127.0.0.1:8765/mcp")


async def call(tool: str, args: dict) -> dict:
    async with streamable_http_client(URL) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        res = await s.call_tool(tool, args)
        text = res.content[0].text  # type: ignore[union-attr]
        try:
            return json.loads(text)
        except ValueError:  # the server answered with a plain error message (for example a bad argument type)
            return {"error": text[:500]}


def exit_code(out: dict) -> int:
    if out.get("error"):
        return 1
    d = str(out.get("execution_directive", ""))
    if d == "HALT_FOR_HUMAN_DECISION":
        return 2
    if d == "RETURN_ABSTENTION" or str(out.get("status", "")).startswith("ABSTAINED"):
        return 3
    return 0


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("tool")
    ap.add_argument("args", nargs="?", default="{}")
    ap.add_argument("--args-file", type=Path)
    a = ap.parse_args()
    args = json.loads(a.args_file.read_text(encoding="utf-8") if a.args_file else a.args)
    try:
        out = asyncio.run(call(a.tool, args))
    except Exception as exc:  # noqa: BLE001 - one clear line for the calling agent
        print(json.dumps({"error": f"{type(exc).__name__}: {str(exc)[:300]}"}))
        return 1
    print(json.dumps(out, ensure_ascii=False, indent=1))
    return exit_code(out)


if __name__ == "__main__":
    sys.exit(main())
