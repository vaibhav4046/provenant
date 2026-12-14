#!/usr/bin/env sh
# Provenant one-line install: curl -fsSL https://github.com/OWNER/provenant/raw/main/skill/provenant/install.sh | sh
# Or from a clone: sh skill/provenant/install.sh
# Installs the `provenant` CLI and the `provenant-mcp` server, starts HydraDB, registers the MCP server with the
# hosts it finds, and copies the agent skill where Claude Code, Codex, Gemini CLI, Cursor, Copilot and Hermes look.
set -eu
REPO="${PROVENANT_REPO:-https://github.com/OWNER/provenant}"

command -v uv >/dev/null 2>&1 || { echo "installing uv"; curl -LsSf https://astral.sh/uv/install.sh | sh; PATH="$HOME/.local/bin:$PATH"; }
uv tool install --force "git+$REPO"   # both console scripts: provenant and provenant-mcp

if command -v docker >/dev/null 2>&1; then
  dir="${PROVENANT_HOME:-$HOME/.provenant}"
  mkdir -p "$dir" && curl -fsSL "$REPO/raw/main/docker-compose.yml" -o "$dir/docker-compose.yml"
  (cd "$dir" && docker compose up -d) && echo "HydraDB starting on bolt://127.0.0.1:7687"
else
  echo "docker not found: start HydraDB yourself (see README), then run: provenant sources"
fi

command -v claude >/dev/null 2>&1 && claude mcp add provenant -- provenant-mcp && echo "registered with Claude Code"
command -v codex  >/dev/null 2>&1 && codex mcp add provenant -- provenant-mcp && echo "registered with Codex"

# Skill dirs: ~/.claude/skills (Claude Code); ~/.agents/skills (Codex, Gemini CLI, Cursor, Copilot, Antigravity);
# ~/.hermes/skills (Hermes Agent, only if installed).
here="$(cd "$(dirname "$0")" 2>/dev/null && pwd || echo .)"
targets="$HOME/.claude/skills $HOME/.agents/skills"
[ -d "$HOME/.hermes" ] && targets="$targets $HOME/.hermes/skills"
for t in $targets; do
  mkdir -p "$t/provenant"
  if [ -f "$here/SKILL.md" ] && [ "$(basename "$0")" = "install.sh" ]; then
    cp -R "$here/." "$t/provenant/"
  else
    curl -fsSL "$REPO/raw/main/skill/provenant/SKILL.md" -o "$t/provenant/SKILL.md"
  fi
  echo "skill copied to $t/provenant"
done

cat <<'MSG'
Done. Check it: provenant sources
Hosts with MCP but no shell (Claude Desktop, Cursor, Kiro, Antigravity, Copilot): add to their MCP config
  {"mcpServers":{"provenant":{"command":"provenant-mcp","args":[]}}}
Hosts with a shell but no MCP (small local models): the skill teaches the `provenant` CLI.
Copilot repo skill: copy SKILL.md to .github/skills/provenant/SKILL.md in your repo.
No LLM API key is needed: your AI is the model.
MSG
