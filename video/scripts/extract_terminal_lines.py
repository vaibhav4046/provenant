"""Turn the real Provenant MCP session log into short terminal lines for the film.

Only text that the session actually produced is kept. Long tool results are cut
to a short, faithful excerpt.
"""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SRC = ROOT / "video" / "capture" / "v6" / "task_A.public.jsonl"
OUT = ROOT / "video" / "src" / "terminal_lines.json"


def short(text: str, n: int = 104) -> str:
    text = " ".join(str(text).split())
    return text if len(text) <= n else text[: n - 1].rstrip() + "…"


def main() -> None:
    events = [json.loads(line) for line in SRC.read_text(encoding="utf-8").splitlines() if line.strip()]
    lines: list[dict] = []
    for ev in events:
        content = ev.get("content")
        if ev["role"] == "assistant" and isinstance(content, list):
            for part in content:
                if part.get("type") == "text":
                    lines.append({"kind": "say", "text": short(part["text"], 96)})
                elif part.get("type") == "tool_use" and part["name"] != "ToolSearch":
                    args = ", ".join(f"{k}={v}" for k, v in (part.get("input") or {}).items())
                    name = part["name"].replace("mcp__provenant__", "")
                    lines.append({"kind": "call", "text": short(f"{name}({args})", 90)})
        elif ev["role"] == "tool_result":
            try:
                data = json.loads(content)
            except (TypeError, ValueError):
                lines.append({"kind": "result", "text": short(content, 104)})
                continue
            if not isinstance(data, dict):
                lines.append({"kind": "result", "text": short(content, 104)})
                continue
            kept: list[str] = []
            for key in ("strong_match", "status", "verdict", "answerable", "execution_directive", "compute_tier"):
                if key in data:
                    kept.append(f"{key}={data[key]}")
            if data.get("cited_lists"):
                kept.append("cited=" + ", ".join(map(str, data["cited_lists"]))[:70])
            if not kept:
                kept.append(short(content, 96))
            lines.append({"kind": "result", "text": " · ".join(kept)})
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(lines, indent=1, ensure_ascii=False), encoding="utf-8")
    print(f"{len(lines)} lines -> {OUT}")


if __name__ == "__main__":
    main()
