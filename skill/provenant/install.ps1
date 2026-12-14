# Provenant one-line install (Windows): irm https://github.com/OWNER/provenant/raw/main/skill/provenant/install.ps1 | iex
# Or from a clone: powershell -File skill\provenant\install.ps1
# Installs the `provenant` CLI and `provenant-mcp`, starts HydraDB, registers MCP hosts, copies the agent skill.
$ErrorActionPreference = "Stop"
$repo = if ($env:PROVENANT_REPO) { $env:PROVENANT_REPO } else { "https://github.com/OWNER/provenant" }

if (-not (Get-Command uv -ErrorAction SilentlyContinue)) {
    Write-Host "installing uv"
    Invoke-RestMethod https://astral.sh/uv/install.ps1 | Invoke-Expression
    $env:Path = "$env:USERPROFILE\.local\bin;$env:Path"
}
uv tool install --force "git+$repo"   # both console scripts: provenant and provenant-mcp

if (Get-Command docker -ErrorAction SilentlyContinue) {
    $dir = if ($env:PROVENANT_HOME) { $env:PROVENANT_HOME } else { "$env:USERPROFILE\.provenant" }
    New-Item -ItemType Directory -Force $dir | Out-Null
    Invoke-WebRequest "$repo/raw/main/docker-compose.yml" -OutFile "$dir\docker-compose.yml"
    Push-Location $dir; docker compose up -d; Pop-Location
    Write-Host "HydraDB starting on bolt://127.0.0.1:7687"
} else {
    Write-Host "docker not found: start HydraDB yourself (see README), then run: provenant sources"
}

if (Get-Command claude -ErrorAction SilentlyContinue) { claude mcp add provenant -- provenant-mcp; Write-Host "registered with Claude Code" }
if (Get-Command codex -ErrorAction SilentlyContinue) { codex mcp add provenant -- provenant-mcp; Write-Host "registered with Codex" }

# Skill dirs: .claude\skills (Claude Code); .agents\skills (Codex, Gemini CLI, Cursor, Copilot, Antigravity);
# .hermes\skills (Hermes Agent, only if installed).
$targets = @("$env:USERPROFILE\.claude\skills", "$env:USERPROFILE\.agents\skills")
if (Test-Path "$env:USERPROFILE\.hermes") { $targets += "$env:USERPROFILE\.hermes\skills" }
$here = if ($PSScriptRoot -and (Test-Path "$PSScriptRoot\SKILL.md")) { $PSScriptRoot } else { $null }
foreach ($t in $targets) {
    $dest = "$t\provenant"
    New-Item -ItemType Directory -Force $dest | Out-Null
    if ($here) { Copy-Item -Recurse -Force "$here\*" $dest }
    else { Invoke-WebRequest "$repo/raw/main/skill/provenant/SKILL.md" -OutFile "$dest\SKILL.md" }
    Write-Host "skill copied to $dest"
}

Write-Host 'Done. Check it: provenant sources'
Write-Host 'MCP-only hosts: add {"mcpServers":{"provenant":{"command":"provenant-mcp","args":[]}}} to their MCP config.'
Write-Host 'Copilot repo skill: copy SKILL.md to .github\skills\provenant\SKILL.md in your repo.'
Write-Host 'No LLM API key needed: your AI is the model.'
