# Provenant with a local model (Ollama)

Provenant never calls a model. A local model only needs to (a) call MCP tools or (b) run shell commands.
Small models do better on the CLI route: one command, one JSON object, an exit code.
Pick a model with tool calling and a large context (Ollama's docs ask for 64k+ for agent CLIs).

Install first: `uv tool install git+https://github.com/OWNER/provenant` (gives `provenant` and `provenant-mcp`),
then check with `provenant sources`.

## 1. Claude Code on Ollama (MCP + skill)

Source: https://docs.ollama.com/integrations/claude-code

```sh
ollama launch claude                       # or set the env vars yourself:
export ANTHROPIC_AUTH_TOKEN=ollama ANTHROPIC_API_KEY="" ANTHROPIC_BASE_URL=http://localhost:11434
claude mcp add provenant -- provenant-mcp
```
Skill: `~/.claude/skills/provenant/SKILL.md` (the installer copies it). Claude settings can override the env
vars; check with `/status`.

## 2. Codex CLI on Ollama (MCP + skill)

Source: https://docs.ollama.com/integrations/codex

```sh
codex --oss                                # or: codex --oss -m gpt-oss:120b
ollama launch codex                        # writes ~/.codex/ollama-launch.config.toml; then codex --profile ollama-launch
codex mcp add provenant -- provenant-mcp   # or paste configs/codex_config.toml into ~/.codex/config.toml
```
Skill: `~/.agents/skills/provenant/SKILL.md` (Codex's user skill dir per its skills docs).
UNVERIFIED: a plain `model_provider = "ollama"` entry in config.toml (not on the Ollama page).

## 3. Goose (MCP host with an Ollama provider)

Source: https://github.com/block/goose (documentation/docs/getting-started/providers.md, guides/config-files.md)

Run `goose configure` -> Configure Providers -> Ollama (host defaults to localhost:11434, `OLLAMA_HOST` for
another), enter a model such as `qwen2.5`. Then add to `~/.config/goose/config.yaml`
(Windows: `%APPDATA%\Block\goose\config\config.yaml`):

```yaml
extensions:
  provenant:
    type: stdio
    name: provenant
    enabled: true
    cmd: provenant-mcp
    args: []
    env_keys: []
    envs: {}
    timeout: 300
```
Goose has no Provenant skill file: paste the steps from `SKILL.md` into the session or its instructions.

## 4. Hermes Agent (NousResearch)

Source: https://hermesagent.com/docs/integrations/providers and https://github.com/NousResearch/hermes-agent

Run `hermes model` -> Custom endpoint -> `http://localhost:11434/v1`, or in `~/.hermes/config.yaml`:
```yaml
model: {default: qwen2.5-coder:32b, provider: custom, base_url: http://localhost:11434/v1, context_length: 64000}
```
Start Ollama with `OLLAMA_CONTEXT_LENGTH=64000 ollama serve`. Skill: `~/.hermes/skills/provenant/SKILL.md`
(the installer copies it when `~/.hermes` exists). Hermes runs shell commands, so the CLI route works.
UNVERIFIED: the exact schema of Hermes' `mcp_servers` block; use the CLI route until you have checked it.

## Any other agent that can run a shell

Give the model `SKILL.md` as its instructions. The loop is:
```sh
provenant prepare "Who is the CEO of Acme?"          # exit 3 = abstain; else note bundle_id
provenant verify <bundle_id> --draft-file draft.txt  # exit 0 proceed, 2 halt for a human, 3 abstain, 1 error
```
