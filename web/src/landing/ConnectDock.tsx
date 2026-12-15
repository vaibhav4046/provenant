import { useState, type CSSProperties, type KeyboardEvent } from "react";
import { CopyButton } from "../ui";
import { ClaudeMark, CopilotMark, CursorMark, OllamaMark, OpenAIMark, OpenCodeMark, SparkleMark } from "./logos";

/** Set this when the repository is public. While it holds the OWNER placeholder, no install link is shown anywhere. */
export const REPO_RAW = "https://github.com/OWNER/provenant/raw/main";
const REPO_READY = !REPO_RAW.includes("OWNER");

const VSCODE_JSON = JSON.stringify({ servers: { provenant: { type: "stdio", command: "provenant-mcp", args: [] } } }, null, 2);
const OPENCODE_JSON = JSON.stringify({
  mcp: {
    servers: {
      provenant: {
        type: "local",
        command: ["provenant-mcp"],
        cwd: "/absolute/path/to/provenant",
      },
    },
  },
}, null, 2);
const MCP_JSON = JSON.stringify({ mcpServers: { provenant: { command: "provenant-mcp", args: [] } } }, null, 2);
const SKILL_SH = `curl -fsSL ${REPO_RAW}/skill/provenant/install.sh | sh`;
const SKILL_PS = `irm ${REPO_RAW}/skill/provenant/install.ps1 | iex`;
const PROMPT =
  "Install the Provenant MCP server (command: provenant-mcp), call provenant_check_sources, then answer my risk questions only through provenant_prepare_evidence and provenant_verify_and_commit.";

type Snippet = { caption: string; code: string };
type ModeId = "json" | "install" | "prompt";
interface Host {
  id: string;
  label: string;
  Mark: (p: { size?: number }) => JSX.Element;
  /** Brand colour of the mark, shown on the selected and hovered tab. */
  brand?: string;
  json: Snippet[];
  install: Snippet[];
}

const skill: Snippet[] = !REPO_READY ? [] : [
  { caption: "macOS / Linux", code: SKILL_SH },
  { caption: "Windows PowerShell", code: SKILL_PS },
];
const json = (caption: string): Snippet[] => [{ caption, code: MCP_JSON }];

const HOSTS: Host[] = [
  { id: "claude-desktop", label: "Claude Desktop", Mark: ClaudeMark, json: json("Add to your config"), install: skill },
  {
    id: "claude-code",
    label: "Claude Code",
    Mark: ClaudeMark,
    json: json("Project .mcp.json"),
    install: [{ caption: "One command", code: "claude mcp add provenant -- provenant-mcp" }],
  },
  {
    id: "codex",
    label: "Codex",
    Mark: OpenAIMark,
    json: [{ caption: "Codex reads TOML: ~/.codex/config.toml", code: '[mcp_servers.provenant]\ncommand = "provenant-mcp"\nargs = []' }],
    install: [{ caption: "One command", code: "codex mcp add provenant -- provenant-mcp" }],
  },
  {
    id: "chatgpt",
    label: "ChatGPT / Cursor / Kiro",
    Mark: CursorMark,
    json: [
      { caption: "Cursor and Kiro: add to your config", code: MCP_JSON },
      { caption: "ChatGPT (remote connector): start the HTTP transport", code: "provenant-mcp --http --port 8765" },
      { caption: "then use this connector URL", code: "http://localhost:8765/mcp" },
    ],
    install: skill,
  },
  {
    id: "opencode",
    label: "OpenCode",
    Mark: OpenCodeMark,
    json: [{ caption: "OpenCode: ~/.config/opencode/opencode.json", code: OPENCODE_JSON }],
    install: [],
  },
  { id: "antigravity", label: "Antigravity / Gemini", Mark: SparkleMark, json: json("Add to your config"), install: skill },
  { id: "copilot", label: "Copilot", Mark: CopilotMark,
    json: [{ caption: "VS Code: .vscode/mcp.json (Copilot agent mode)", code: VSCODE_JSON }], install: skill },
  {
    id: "ollama",
    label: "Local Ollama",
    Mark: OllamaMark,
    json: json("Any app that drives your local Ollama model"),
    install: skill,
  },
];

const MODES: { id: ModeId; label: string }[] = [
  { id: "json", label: "Config file" },
  { id: "install", label: "One-line install" },
  { id: "prompt", label: "Paste a prompt" },
];

// Brand colours (each is the owner's public brand colour, readable on the dark dock).
const BRAND = new Map<Host["Mark"], string>([
  [ClaudeMark, "#D97757"],
  [OpenAIMark, "#10A37F"],
  [CursorMark, "#F4F4F5"],
  [SparkleMark, "#8AB4F8"],
  [CopilotMark, "#A371F7"],
  [OllamaMark, "#FFFFFF"],
  [OpenCodeMark, "#94A3B8"],
]);

export function ConnectDock() {
  const [hostId, setHostId] = useState(HOSTS[1].id);
  const [mode, setMode] = useState<ModeId>("install");
  const host = HOSTS.find((h) => h.id === hostId) ?? HOSTS[0];
  // A host with no install line yet falls back to its config file.
  const shownMode: ModeId = mode === "install" && host.install.length === 0 ? "json" : mode;
  const modes = MODES.filter((m) => m.id !== "install" || host.install.length > 0);
  const snippets: Snippet[] =
    shownMode === "prompt" ? [{ caption: `Paste into ${host.label}`, code: PROMPT }] : shownMode === "json" ? host.json : host.install;

  // Arrow keys move between host tabs (WAI-ARIA tabs pattern).
  function onKey(e: KeyboardEvent) {
    const i = HOSTS.findIndex((h) => h.id === hostId);
    const next = e.key === "ArrowRight" || e.key === "ArrowDown" ? i + 1 : e.key === "ArrowLeft" || e.key === "ArrowUp" ? i - 1 : null;
    if (next === null) return;
    e.preventDefault();
    const h = HOSTS[(next + HOSTS.length) % HOSTS.length];
    setHostId(h.id);
    document.getElementById(`host-${h.id}`)?.focus();
  }

  return (
    <section className="dock glass" aria-labelledby="dock-title">
      <div className="dock-head">
        <h2 id="dock-title" className="sr-only">Connect your AI</h2>
        <p className="dock-badge">Pick your AI, then copy one line.</p>
      </div>
      <div className="dock-body">
        <div className="dock-hosts" role="tablist" aria-label="AI host" aria-orientation="vertical" onKeyDown={onKey}>
          {HOSTS.map((h) => (
            <button
              key={h.id}
              id={`host-${h.id}`}
              type="button"
              role="tab"
              aria-selected={h.id === hostId}
              aria-controls="dock-panel"
              tabIndex={h.id === hostId ? 0 : -1}
              className="dock-host"
              style={{ "--brand": h.brand ?? BRAND.get(h.Mark) } as CSSProperties}
              onClick={() => setHostId(h.id)}
            >
              <h.Mark />
              <span>{h.label}</span>
            </button>
          ))}
        </div>
        <div id="dock-panel" role="tabpanel" aria-labelledby={`host-${host.id}`} className="dock-panel">
          <div className="seg" role="radiogroup" aria-label="Connection method">
            {modes.map((m) => (
              <button
                key={m.id}
                type="button"
                role="radio"
                aria-checked={shownMode === m.id}
                className="seg-btn"
                onClick={() => setMode(m.id)}
              >
                {m.label}
              </button>
            ))}
          </div>
          <div key={`${host.id}-${shownMode}`} className="dock-swap">
          {snippets.map((s) => (
            <figure key={s.caption + s.code} className="snippet">
              <figcaption>
                <span>{s.caption}</span>
                <CopyButton text={s.code} />
              </figcaption>
              <pre>
                <code>{s.code}</code>
              </pre>
            </figure>
          ))}
          </div>
          <p className="dock-foot">Other compatible apps work too.</p>
        </div>
      </div>
    </section>
  );
}
