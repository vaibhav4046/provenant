"""End-to-end MCP check over stdio, the way Claude Code / Codex / Copilot connect. No API key anywhere.

  python scripts/mcp_smoke.py "Who leads the company now?"

This script plays the host: it calls the tools and writes the draft itself (quoting evidence record [1]), then
submits a second draft with a citation that points at nothing, which must halt for a human.
"""

from __future__ import annotations

import asyncio
import json
import os
import sys

from mcp.client.session import ClientSession
from mcp.client.stdio import StdioServerParameters, stdio_client


def _json(result: object) -> dict:
    return json.loads(result.content[0].text)  # type: ignore[attr-defined]


async def main(question: str) -> int:
    exe = os.path.join(os.path.dirname(sys.executable), "provenant-mcp")
    params = StdioServerParameters(command=exe, env=dict(os.environ))  # server makes no LLM call; it needs no model key
    async with stdio_client(params) as (r, w), ClientSession(r, w) as s:
        await s.initialize()
        tools = [t.name for t in (await s.list_tools()).tools]
        print(f"tools ({len(tools)}):", ", ".join(tools))
        src = _json(await s.call_tool("provenant_check_sources", {}))
        print("check_sources:", json.dumps(src)[:300])
        ev = _json(await s.call_tool("provenant_prepare_evidence", {"question": question}))
        print("prepare_evidence keys:", sorted(ev))
        if ev.get("abstain") or not ev.get("bundle_id"):
            print("abstained / no bundle:", json.dumps(ev)[:400])
            return 0
        first = (ev.get("records") or [{}])[0]
        snippet = str(first.get("text") or first.get("fact") or first)[:160]
        good = f"Answer: see evidence.\nEvidence: {snippet} [1]"
        ok = _json(
            await s.call_tool("provenant_verify_and_commit", {"bundle_id": ev["bundle_id"], "draft_answer": good})
        )
        print("commit (cited [1]):", ok.get("execution_directive"), "| citations:", ok.get("citations"))
        bad = "Answer: Acme.\nEvidence: Acme was acquired last week [99]"
        no = _json(
            await s.call_tool("provenant_verify_and_commit", {"bundle_id": ev["bundle_id"], "draft_answer": bad})
        )
        print(
            "commit (fake [99]):",
            no.get("execution_directive"),
            "| policies:",
            no.get("policy_hits") or no.get("flags"),
        )
        audit = _json(await s.call_tool("provenant_verify_audit_trail", {}))
        print("audit:", audit)
        return 0 if no.get("execution_directive") != "PROCEED" else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main(sys.argv[1] if len(sys.argv) > 1 else "Who is the CEO of OpenAI?")))
