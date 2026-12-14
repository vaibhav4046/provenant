"""Run three real Claude Code sessions at once, each with the Provenant MCP server, and timestamp every output line.

Output: task_<name>.jsonl, one line per stream event: {"t": seconds since start, "event": <claude stream-json event>}.
Nothing here is scripted output: each line comes from the claude CLI.
"""

import json
import subprocess
import threading
import time
from pathlib import Path

HERE = Path(__file__).parent
MCP = "D:/tmp/provenant_demo/mcp.json"
RULE = (
    "Use only the Provenant MCP tools. Follow the instructions that each tool returns. "
    "Keep the final report under 120 words, in plain English."
)
TASKS = {
    "vendor": "I am a third-party risk analyst. Did Okta report a security breach in late 2023, and what was "
    "affected? Get the evidence with provenant_prepare_evidence, write a short answer that cites each claim as [n], "
    "then check it with provenant_verify_and_commit. Tell me the answer, the citation check result, and whether a "
    "person must sign.",
    "leadership": "I am a risk analyst. According to the records, who was the CEO of OpenAI on 18 November 2023, and "
    "who is the CEO after 21 November 2023? Get the evidence with provenant_prepare_evidence, write a short answer "
    "that cites each claim as [n], then check it with provenant_verify_and_commit. Tell me the answer, the citation "
    "check result, and whether a person must sign.",
    "payee": "I am a payments analyst. A new payee named Farah Exchange asks for a wire. Screen the name with "
    "provenant_screen_entity. Tell me what it found and whether a person must decide.",
}


def run(name: str, prompt: str, t0: float) -> None:
    cmd = [
        "claude.cmd", "-p", prompt, "--mcp-config", MCP, "--strict-mcp-config",
        "--allowedTools", "mcp__provenant__*", "--model", "haiku", "--append-system-prompt", RULE,
        "--output-format", "stream-json", "--verbose", "--disable-slash-commands",
    ]  # fmt: skip
    with (HERE / f"task_{name}.jsonl").open("w", encoding="utf-8") as out:
        p = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL, stdin=subprocess.DEVNULL,
            cwd="D:/tmp/provenant_demo", encoding="utf-8", errors="replace",
        )  # fmt: skip
        for line in p.stdout:  # type: ignore[union-attr]
            line = line.strip()
            if not line:
                continue
            try:
                ev = json.loads(line)
            except ValueError:
                continue
            out.write(json.dumps({"t": round(time.time() - t0, 2), "event": ev}, ensure_ascii=False) + "\n")
            out.flush()
        p.wait()


def main() -> None:
    t0 = time.time()
    threads = [threading.Thread(target=run, args=(n, q, t0)) for n, q in TASKS.items()]
    for th in threads:
        th.start()
    for th in threads:
        th.join()
    (HERE / "run_meta.json").write_text(
        json.dumps({"started_unix": t0, "wall_seconds": round(time.time() - t0, 1), "tasks": TASKS}, indent=1),
        encoding="utf-8",
    )


if __name__ == "__main__":
    main()
