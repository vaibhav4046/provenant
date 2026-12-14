# One-prompt connect

Paste this into Claude Code, Codex, Gemini CLI / Antigravity, Cursor, Kiro, Copilot agent mode, Hermes, or any
agent that can run shell commands:

> Install Provenant: run `uv tool install git+https://github.com/OWNER/provenant` (this gives the `provenant` CLI
> and the `provenant-mcp` server), start HydraDB with `docker compose up -d` from that repo's
> `docker-compose.yml`, register `provenant-mcp` as an MCP server in this app if it supports MCP, and copy the
> repo's `skill/provenant/` folder into this app's skills folder. Then run `provenant sources`. From now on,
> answer my risk questions only through the Provenant loop in `SKILL.md` (prepare, draft with [n] citations,
> verify) and obey the `execution_directive` it returns.

## Install the skill from a clone

```sh
git clone https://github.com/OWNER/provenant && cd provenant
sh skill/provenant/install.sh          # Windows: powershell -File skill\provenant\install.ps1
```

Or copy `skill/provenant/` by hand:

| Host | Skill folder |
|------|--------------|
| Claude Code | `~/.claude/skills/provenant/` |
| Codex CLI, Gemini CLI, Cursor, Copilot, Antigravity | `~/.agents/skills/provenant/` (user) or `.agents/skills/provenant/` (repo) |
| GitHub Copilot (repo) | `.github/skills/provenant/` |
| Hermes Agent | `~/.hermes/skills/provenant/` |

Copilot also reads repo-wide instructions from `.github/copilot-instructions.md`; a line there such as
"For risk questions follow `.github/skills/provenant/SKILL.md`" works on surfaces without skills.

Sources (checked 2026-12-14): Codex https://learn.chatgpt.com/docs/build-skills, Copilot
https://docs.github.com/en/copilot/concepts/agents/about-agent-skills, Gemini CLI
https://geminicli.com/docs/cli/skills/, Antigravity https://antigravity.google/docs/skills.md.
UNVERIFIED: `~/.codex/skills` (not in Codex docs; Cursor loads it for compatibility).

## Hosts without a shell or without MCP

- No shell (Claude Desktop, ChatGPT): use `configs/mcp_servers.json`, or for URL-only hosts start
  `provenant-mcp --http --port 8765` and connect `http://127.0.0.1:8765/mcp` (`configs/remote_http.json`).
- No MCP but a shell: the skill teaches the `provenant` CLI (JSON on stdout, exit codes 0/1/2/3).
- Local models (Ollama): see `configs/ollama.md`. Provenant itself never calls the model.
