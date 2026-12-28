// "How it works": buyer-facing system map, HydraDB speed layer, 4-step user flow, and live proof strip.
import { Chip, NodeGlyph } from "../ui/signature";

const LOOP_STEPS = [
  {
    n: "01",
    tool: "provenant_check_sources",
    title: "Inspect connected truth",
    body: "Reads active HydraDB namespaces (proofgraph, sanctions), 17 policy packs (POL-001..050), and Obsidian or GitHub memory. Calls no LLM.",
    badge: "0 LLM tokens",
    tone: "blue" as const,
  },
  {
    n: "02",
    tool: "provenant_prepare_evidence",
    title: "Gate and walk HydraDB",
    body: "Stops unconnected questions at 0 tokens. Walks multi-hop graph paths into a fenced packet (1,500 tokens max).",
    badge: "78.8% hit@4",
    tone: "teal" as const,
  },
  {
    n: "03",
    tool: "Host AI synthesis",
    title: "Draft with [n] citations",
    body: "Your AI (Claude, ChatGPT, Copilot, OpenCode, or Ollama) writes the answer from packet records and cites [n] on each claim.",
    badge: "Any host model",
    tone: "blue" as const,
  },
  {
    n: "04",
    tool: "provenant_verify_and_commit",
    title: "Verify, gate, and audit",
    body: "Checks every [n] citation against source records. Applies 50 risk rules, locks high-risk hits, and logs a SHA-256 chain.",
    badge: "100% checked",
    tone: "amber" as const,
  },
];

const EXTRA_FLOWS = [
  {
    name: "High-risk refine loop",
    tools: "provenant_refine_start -> provenant_refine_select",
    detail: "Scores candidate drafts against one evidence packet on citations, figures, superseded facts, and source diversity. Uses no LLM judge.",
    tone: "teal" as const,
  },
  {
    name: "Sanctions screening",
    tools: "provenant_screen_entity",
    detail: "Screens 74,541 OpenSanctions records in HydraDB (loaded in 49.8 s). Matches at 0.85 or higher halt for a human.",
    tone: "amber" as const,
  },
  {
    name: "Human sign-off lock",
    tools: "Decision Inbox / provenant_review_next",
    detail: "Blocks AI hosts from approving their own findings. A named reviewer approves or rejects each ticket in the inbox.",
    tone: "magenta" as const,
  },
];

const HYDRADB_TECH = [
  {
    title: "Anchored per-ID seeks",
    metric: "~4 ms vs ~0.4 s",
    detail: "Rewrites list scans into parallel equality seeks inside HydraDB, returning identical ordered rows 100x faster.",
  },
  {
    title: "Per-entity edge cache",
    metric: "200k edge lists",
    detail: "Caches complete entity edge lists in memory between writes so repeated hub reads skip extra Bolt round-trips.",
  },
  {
    title: "Name-word seed index",
    metric: "21,576 entities",
    detail: "Maps stemmed entity words to IDs (200 max per term) instead of scanning every node on each query.",
  },
  {
    title: "Emptiness probe and pools",
    metric: "128 pooled conns",
    detail: "Runs a 1-row label probe to skip scans on empty labels, backed by 128 pooled Bolt connections.",
  },
  {
    title: "Date-versioned edges",
    metric: "contradiction=\"supersede\"",
    detail: "Shows what changed, when it changed, and which source replaced the older edge.",
  },
  {
    title: "Synthetic scale check",
    metric: "9.8 ms 2-hop p50",
    detail: "Measured on 10,000 synthetic vendors (44,997 rows): 4.7 ms name seek and 9.8 ms 2-hop median, 0 errors.",
  },
];

const PROOF_CARDS = [
  {
    label: "Live Opus vs. Haiku + Provenant",
    value: "3/3 vs 0/3",
    detail: "Sanctions hits caught and halted in one take. Refused to guess on missing court records.",
    tone: "teal" as const,
  },
  {
    label: "MultiHop-RAG Hit@4",
    value: "78.8% vs 58.6%",
    detail: "Graph traversal beats vector RAG by 20.1 points. Plain keyword search scores 80.1%, a tie.",
    tone: "blue" as const,
  },
  {
    label: "Citation integrity (500 queries)",
    value: "100.0%",
    detail: "0 errors across 500 benchmark questions, and 60/60 machine-checked citations on the analyst suite.",
    tone: "amber" as const,
  },
];

export function HowItWorks() {
  return (
    <section id="how-it-works" className="lp-section" aria-labelledby="how-title">
      <div className="lp-section-head" data-reveal>
        <h2 id="how-title">How it works</h2>
        <p>
          HydraDB stores the dated entity graph and sanctions list. Provenant walks the graph, checks every citation, and locks risky answers for sign-off.
        </p>
      </div>

      {/* System Architecture Map (SVG) */}
      <figure className="lp-arch-card" data-reveal>
        <div className="lp-arch-head">
          <Chip tone="blue" glyph>
            System architecture
          </Chip>
          <span className="lp-quiet">Zero-key MCP engine + HydraDB graph namespaces + SHA-256 audit log</span>
        </div>
        <div className="lp-arch-svg-wrap" role="region" aria-label="Architecture diagram, scrolls sideways" tabIndex={0}>
          <svg
            viewBox="0 0 1120 500"
            className="lp-arch-svg"
            role="img"
            aria-label="Provenant architecture diagram showing HydraDB namespaces proofgraph and sanctions, plus the runtime MCP verification loop across check_answerable, PPR retrieval, host AI drafting, citation verification, 50 risk rules, Decision Inbox, and SHA-256 audit log."
          >
            <defs>
              <linearGradient id="archBlue" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="#60a5fa" stopOpacity="0.24" />
                <stop offset="100%" stopColor="#38bdf8" stopOpacity="0.06" />
              </linearGradient>
              <linearGradient id="archTeal" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="#2dd4bf" stopOpacity="0.22" />
                <stop offset="100%" stopColor="#4da3f5" stopOpacity="0.06" />
              </linearGradient>
              <linearGradient id="archAmber" x1="0" y1="0" x2="1" y2="1">
                <stop offset="0%" stopColor="#f2bc4b" stopOpacity="0.22" />
                <stop offset="100%" stopColor="#f0834f" stopOpacity="0.06" />
              </linearGradient>
              <marker id="arrowBlue" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                <path d="M 0 1 L 8 5 L 0 9 z" fill="#60a5fa" />
              </marker>
              <marker id="arrowTeal" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                <path d="M 0 1 L 8 5 L 0 9 z" fill="#2dd4bf" />
              </marker>
              <marker id="arrowAmber" viewBox="0 0 10 10" refX="8" refY="5" markerWidth="6" markerHeight="6" orient="auto-start-reverse">
                <path d="M 0 1 L 8 5 L 0 9 z" fill="#f2bc4b" />
              </marker>
            </defs>

            <rect x="16" y="16" width="1088" height="148" rx="16" fill="rgba(255,255,255,0.02)" stroke="rgba(255,255,255,0.09)" />
            <text x="34" y="42" fill="#94a3b8" fontSize="12" fontWeight="600" letterSpacing="0.08em">
              1. GRAPH &amp; SANCTIONS STORE (HYDRADB OVER BOLT · $0 LLM)
            </text>

            <rect x="16" y="182" width="1088" height="302" rx="16" fill="rgba(59,130,246,0.03)" stroke="rgba(96,165,250,0.22)" />
            <text x="34" y="208" fill="#9ecbff" fontSize="12" fontWeight="600" letterSpacing="0.08em">
              2. QUESTION-TIME VERIFICATION &amp; SIGN-OFF LOOP (MCP / CLI)
            </text>

            <g>
              <rect x="36" y="60" width="210" height="84" rx="12" fill="url(#archBlue)" stroke="rgba(96,165,250,0.45)" />
              <text x="52" y="86" fill="#f5f5f7" fontSize="14" fontWeight="700">609 Source Articles</text>
              <text x="52" y="106" fill="#cbd5e1" fontSize="12">Entity extraction</text>
              <text x="52" y="124" fill="#94a3b8" fontSize="11">$0 ingestion cost</text>
            </g>

            <line x1="246" y1="102" x2="294" y2="102" stroke="#60a5fa" strokeWidth="1.8" markerEnd="url(#arrowBlue)" />

            <g>
              <rect x="300" y="60" width="235" height="84" rx="12" fill="url(#archTeal)" stroke="rgba(45,212,191,0.45)" />
              <text x="316" y="86" fill="#f5f5f7" fontSize="14" fontWeight="700">SelfGraph Insert</text>
              <text x="316" y="106" fill="#cbd5e1" fontSize="12">contradiction=&quot;supersede&quot;</text>
              <text x="316" y="124" fill="#94a3b8" fontSize="11">Retires superseded edges</text>
            </g>

            <line x1="535" y1="102" x2="583" y2="102" stroke="#2dd4bf" strokeWidth="1.8" markerEnd="url(#arrowTeal)" />

            <g>
              <rect x="590" y="60" width="245" height="84" rx="12" fill="#0b1220" stroke="rgba(96,165,250,0.55)" strokeWidth="1.5" />
              <text x="606" y="86" fill="#9ecbff" fontSize="14" fontWeight="700">HydraDB: proofgraph</text>
              <text x="606" y="106" fill="#cbd5e1" fontSize="12">21,576 entities · Name index</text>
              <text x="606" y="124" fill="#94a3b8" fontSize="11">Dated edges + history</text>
            </g>

            <g>
              <rect x="855" y="60" width="230" height="84" rx="12" fill="url(#archAmber)" stroke="rgba(242,188,75,0.45)" />
              <text x="871" y="86" fill="#f5f5f7" fontSize="14" fontWeight="700">HydraDB: sanctions</text>
              <text x="871" y="106" fill="#cbd5e1" fontSize="12">74,541 OpenSanctions</text>
              <text x="871" y="124" fill="#94a3b8" fontSize="11">Loaded in 49.8 s (1,497/s)</text>
            </g>

            <line x1="712" y1="144" x2="712" y2="230" stroke="#2dd4bf" strokeWidth="1.8" strokeDasharray="4 4" markerEnd="url(#arrowTeal)" />
            <line x1="970" y1="144" x2="970" y2="372" stroke="#f2bc4b" strokeWidth="1.8" strokeDasharray="4 4" markerEnd="url(#arrowAmber)" />

            <g>
              <rect x="36" y="232" width="185" height="92" rx="12" fill="#0b1220" stroke="rgba(255,255,255,0.22)" />
              <text x="52" y="258" fill="#f5f5f7" fontSize="14" fontWeight="700">Connect Your AI</text>
              <text x="52" y="278" fill="#cbd5e1" fontSize="12">Claude · ChatGPT · OpenCode · Ollama</text>
              <text x="52" y="298" fill="#94a3b8" fontSize="11">No extra API key</text>
            </g>

            <line x1="221" y1="278" x2="262" y2="278" stroke="#60a5fa" strokeWidth="1.8" markerEnd="url(#arrowBlue)" />

            <g>
              <rect x="268" y="232" width="215" height="92" rx="12" fill="url(#archBlue)" stroke="rgba(96,165,250,0.5)" />
              <text x="284" y="258" fill="#f5f5f7" fontSize="14" fontWeight="700">Stop Missing Links</text>
              <text x="284" y="278" fill="#cbd5e1" fontSize="12">check_answerable (depth 3)</text>
              <text x="284" y="298" fill="#9ecbff" fontSize="11">Unlinked? Stop at 0 tokens</text>
            </g>

            <line x1="483" y1="278" x2="524" y2="278" stroke="#2dd4bf" strokeWidth="1.8" markerEnd="url(#arrowTeal)" />

            <g>
              <rect x="530" y="232" width="275" height="92" rx="12" fill="url(#archTeal)" stroke="rgba(45,212,191,0.55)" />
              <text x="546" y="258" fill="#f5f5f7" fontSize="14" fontWeight="700">Walk the Graph</text>
              <text x="546" y="278" fill="#cbd5e1" fontSize="12">PPR depth 2 · 20 seeds · skip hubs</text>
              <text x="546" y="298" fill="#94a3b8" fontSize="11">Anchored seeks + edge cache</text>
            </g>

            <line x1="805" y1="278" x2="846" y2="278" stroke="#2dd4bf" strokeWidth="1.8" markerEnd="url(#arrowTeal)" />

            <g>
              <rect x="852" y="232" width="233" height="92" rx="12" fill="#0b1220" stroke="rgba(96,165,250,0.45)" />
              <text x="868" y="258" fill="#f5f5f7" fontSize="14" fontWeight="700">Fenced Evidence Packet</text>
              <text x="868" y="278" fill="#cbd5e1" fontSize="12">&lt;= 1,500 tokens + bundle_id</text>
              <text x="868" y="298" fill="#94a3b8" fontSize="11">Numbered records + date alerts</text>
            </g>

            <path d="M 968 324 L 968 350 L 128 350 L 128 372" fill="none" stroke="#60a5fa" strokeWidth="1.6" strokeDasharray="4 3" markerEnd="url(#arrowBlue)" />
            <text x="415" y="344" fill="#9ecbff" fontSize="11" fontWeight="600">
              Your AI writes cited draft [n] from packet only → sends to verify_and_commit
            </text>

            <g>
              <rect x="36" y="376" width="225" height="90" rx="12" fill="url(#archBlue)" stroke="rgba(96,165,250,0.5)" />
              <text x="52" y="402" fill="#f5f5f7" fontSize="14" fontWeight="700">Check Every Source</text>
              <text x="52" y="422" fill="#cbd5e1" fontSize="12">Verifies every [n] vs record</text>
              <text x="52" y="442" fill="#94a3b8" fontSize="11">Broken cite triggers POL-006</text>
            </g>

            <line x1="261" y1="421" x2="302" y2="421" stroke="#f2bc4b" strokeWidth="1.8" markerEnd="url(#arrowAmber)" />

            <g>
              <rect x="308" y="376" width="235" height="90" rx="12" fill="url(#archAmber)" stroke="rgba(242,188,75,0.55)" />
              <text x="324" y="402" fill="#f5f5f7" fontSize="14" fontWeight="700">50 Dynamic Risk Rules</text>
              <text x="324" y="422" fill="#cbd5e1" fontSize="12">POL-001..050 across 17 packs</text>
              <text x="324" y="442" fill="#94a3b8" fontSize="11">Rules only escalate, never lower</text>
            </g>

            <line x1="543" y1="421" x2="584" y2="421" stroke="#f2bc4b" strokeWidth="1.8" markerEnd="url(#arrowAmber)" />

            <g>
              <rect x="590" y="376" width="235" height="90" rx="12" fill="#0b1220" stroke="rgba(240,131,79,0.55)" />
              <text x="606" y="402" fill="#f5f5f7" fontSize="14" fontWeight="700">Execution Directive</text>
              <text x="606" y="422" fill="#2dd4bf" fontSize="11" fontWeight="600">PROCEED_AUTONOMOUSLY</text>
              <text x="606" y="439" fill="#f2bc4b" fontSize="11" fontWeight="600">HALT_FOR_HUMAN_DECISION</text>
              <text x="606" y="456" fill="#94a3b8" fontSize="11">RETURN_ABSTENTION</text>
            </g>

            <line x1="825" y1="421" x2="862" y2="421" stroke="#f2bc4b" strokeWidth="1.8" markerEnd="url(#arrowAmber)" />

            <g>
              <rect x="868" y="376" width="217" height="90" rx="12" fill="rgba(229,80,143,0.12)" stroke="rgba(229,80,143,0.5)" />
              <text x="884" y="402" fill="#f5f5f7" fontSize="14" fontWeight="700">Inbox &amp; Audit Log</text>
              <text x="884" y="422" fill="#cbd5e1" fontSize="12">Human sign-off ticket</text>
              <text x="884" y="442" fill="#94a3b8" fontSize="11">SHA-256 chain + HMAC A2A</text>
            </g>
          </svg>
        </div>
      </figure>

      {/* End-to-End User Flow */}
      <div className="lp-arch-subhead" data-reveal>
        <h3>4-step user flow</h3>
        <p>Every AI host runs the same 4-step contract across 26 MCP tools (including dynamic policy rules, Entity 360, and JSON-LD).</p>
      </div>
      <div className="lp-flow-grid">
        {LOOP_STEPS.map((s) => (
          <article key={s.n} className={`lp-flow-card sg-tone-${s.tone}`} data-reveal>
            <div className="lp-flow-top">
              <span className="lp-flow-num num">{s.n}</span>
              <Chip tone={s.tone} mono>
                {s.badge}
              </Chip>
            </div>
            <h4>{s.title}</h4>
            <code className="lp-flow-tool">{s.tool}</code>
            <p>{s.body}</p>
          </article>
        ))}
      </div>

      {/* Specialized Flows */}
      <div className="lp-extra-grid">
        {EXTRA_FLOWS.map((f) => (
          <article key={f.name} className={`lp-extra-card sg-tone-${f.tone}`} data-reveal>
            <div className="lp-extra-title">
              <NodeGlyph live tone={f.tone} size={22} />
              <h4>{f.name}</h4>
            </div>
            <code className="lp-flow-tool">{f.tools}</code>
            <p>{f.detail}</p>
          </article>
        ))}
      </div>

      {/* HydraDB & SelfGraph Speed Layer */}
      <div className="lp-arch-subhead" data-reveal>
        <h3>HydraDB speed layer</h3>
        <p>Measured query optimizations in <code>src/provenant/graph_store.py</code> keep multi-hop walks fast without changing results.</p>
      </div>
      <div className="lp-tech-grid">
        {HYDRADB_TECH.map((t) => (
          <article key={t.title} className="lp-tech-card" data-reveal>
            <div className="lp-tech-head">
              <h4>{t.title}</h4>
              <span className="lp-tech-metric num">{t.metric}</span>
            </div>
            <p>{t.detail}</p>
          </article>
        ))}
      </div>

      {/* Live Proof Strip */}
      <div className="lp-arch-subhead" data-reveal>
        <h3>Verified proof</h3>
        <p>Every number comes straight from the live session recording and frozen MultiHop-RAG evaluation.</p>
      </div>
      <div className="lp-extra-grid">
        {PROOF_CARDS.map((c) => (
          <article key={c.label} className={`lp-extra-card sg-tone-${c.tone}`} data-reveal>
            <div className="lp-tech-head">
              <h4>{c.label}</h4>
              <span className="lp-tech-metric num">{c.value}</span>
            </div>
            <p>{c.detail}</p>
          </article>
        ))}
      </div>
    </section>
  );
}
