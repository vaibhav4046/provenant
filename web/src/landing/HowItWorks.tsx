// "How it works": grounded system architecture map, HydraDB + SelfGraph techniques, and end-to-end user flow.
import { Chip, NodeGlyph } from "../ui/signature";

const LOOP_STEPS = [
  {
    n: "01",
    tool: "provenant_check_sources",
    title: "Inspect connected truth",
    body: "Reads active HydraDB namespaces (proofgraph corpus, sanctions), 11 policy packs (POL-001..027), and Obsidian / GitHub memory. Calls no LLM.",
    badge: "0 LLM tokens",
    tone: "blue" as const,
  },
  {
    n: "02",
    tool: "provenant_prepare_evidence",
    title: "Gate & walk HydraDB",
    body: "Runs SelfGraph check_answerable (depth 3) first—unanswerable questions abstain at 0 tokens. Else walks PPR (depth 2, 20 seeds, hubs skipped) into a fenced <= 1,500-token packet.",
    badge: "78.7% hit@4",
    tone: "teal" as const,
  },
  {
    n: "03",
    tool: "Host AI synthesis",
    title: "Draft with [n] citations",
    body: "Your AI (Claude, Codex, Copilot, or local Ollama) writes the answer strictly from <untrusted_evidence> records, citing [n] on every factual claim.",
    badge: "Any host model",
    tone: "blue" as const,
  },
  {
    n: "04",
    tool: "provenant_verify_and_commit",
    title: "Verify, govern & audit",
    body: "SelfGraph check_citations checks every [n]. 27 deterministic rules evaluate the draft. High-risk hits lock a Decision Inbox ticket and append a SHA-256 hash-chained audit entry.",
    badge: "100% checked",
    tone: "amber" as const,
  },
];

const EXTRA_FLOWS = [
  {
    name: "High-risk refine loop",
    tools: "provenant_refine_start -> provenant_refine_select",
    detail: "Generates k candidate strategies from one packet and scores drafts deterministically (citations, grounded steps, unsupported figures, superseded facts, source diversity) with no LLM judge.",
    tone: "teal" as const,
  },
  {
    name: "Sanctions screening",
    tools: "provenant_screen_entity",
    detail: "Queries 74,541 OpenSanctions entities in HydraDB namespace `sanctions` (loaded in 49.8 s). Exact alias or score >= 0.85 returns HALT_FOR_HUMAN_DECISION citing the list.",
    tone: "amber" as const,
  },
  {
    name: "Human sign-off boundary",
    tools: "Decision Inbox / provenant_review_next",
    detail: "MCP disposition mutations are blocked by default so an AI host cannot self-approve. A human reviews evidence and rules in the dashboard or via MCP elicitation.",
    tone: "magenta" as const,
  },
];

const HYDRADB_TECH = [
  {
    title: "Anchored per-ID seeks",
    metric: "~4 ms vs ~0.4 s",
    detail: "SeekingHydraDBStore rewrites `IN $list` lookups (which HydraDB 0.5.0 plans as full label scans) into parallel equality seeks (`_SEEK_CONCURRENCY = 16`), returning identical ordered rows.",
  },
  {
    title: "Per-entity edge cache",
    metric: "200k edge lists",
    detail: "Depth-2 answerability checks read ~12,000 mostly-hub edge lists per question. Complete lists are cached in memory and invalidated on any write cypher.",
  },
  {
    title: "Name-word seed index",
    metric: "21,576 entities",
    detail: "PGNameToken maps stemmed entity tokens to IDs (limit 200 per term), avoiding full entity scans during seed lookup.",
  },
  {
    title: "Emptiness probe & pools",
    metric: "128 pooled conns",
    detail: "A 1-row label probe skips unanchored edge scans on empty labels (e.g. Profile), backed by 128-connection Bolt pools and 240 s query limits.",
  },
  {
    title: "Temporal supersede graph",
    metric: "contradiction=\"supersede\"",
    detail: "Newer facts retire older edges (`is_current=false`) without deleting history, enabling both current and as-of-date queries.",
  },
  {
    title: "Synthetic scale check",
    metric: "9.8 ms 2-hop p50",
    detail: "Verified on 10,000 synthetic vendors (44,997 rows): 4.7 ms name seek, 9.8 ms 2-hop, 9.9 ms 3-hop median, 0 wrong results.",
  },
];

export function HowItWorks() {
  return (
    <section id="how-it-works" className="lp-section" aria-labelledby="how-title">
      <div className="lp-section-head" data-reveal>
        <h2 id="how-title">How it works under the hood</h2>
        <p>
          HydraDB stores the temporal graph and sanctions index; SelfGraph builds, walks, and verifies citations; Provenant enforces 27 risk rules and human sign-off.
        </p>
      </div>

      {/* System Architecture Map (SVG) */}
      <figure className="lp-arch-card" data-reveal>
        <div className="lp-arch-head">
          <Chip tone="blue" glyph>
            System architecture map
          </Chip>
          <span className="lp-quiet">Ingest path ($0 LLM) + Runtime MCP / CLI verification loop + HydraDB namespaces</span>
        </div>
        <div className="lp-arch-svg-wrap">
          <svg
            viewBox="0 0 1120 500"
            className="lp-arch-svg"
            role="img"
            aria-label="Provenant architecture diagram showing offline spaCy and SelfGraph ingestion into HydraDB Bolt namespaces proofgraph and sanctions, and runtime MCP flow through check_answerable, PPR retrieval, host AI drafting, citation verification, 27 risk rules, Decision Inbox, and SHA-256 audit log."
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

            {/* Zone Backgrounds */}
            <rect x="16" y="16" width="1088" height="148" rx="16" fill="rgba(255,255,255,0.02)" stroke="rgba(255,255,255,0.09)" />
            <text x="34" y="42" fill="#94a3b8" fontSize="12" fontWeight="600" letterSpacing="0.08em">
              1. OFFLINE INGEST &amp; GRAPH STORE (HYDRADB 0.5.0 OVER BOLT · $0 LLM)
            </text>

            <rect x="16" y="182" width="1088" height="302" rx="16" fill="rgba(59,130,246,0.03)" stroke="rgba(96,165,250,0.22)" />
            <text x="34" y="208" fill="#9ecbff" fontSize="12" fontWeight="600" letterSpacing="0.08em">
              2. RUNTIME VERIFICATION &amp; GOVERNANCE LOOP (PROVENANT MCP / CLI + HOST AI)
            </text>

            {/* Row 1: Ingest */}
            <g>
              <rect x="36" y="60" width="210" height="84" rx="12" fill="url(#archBlue)" stroke="rgba(96,165,250,0.45)" />
              <text x="52" y="86" fill="#f5f5f7" fontSize="14" fontWeight="700">609 News Articles</text>
              <text x="52" y="106" fill="#cbd5e1" fontSize="12">spaCy en_core_web_sm</text>
              <text x="52" y="124" fill="#94a3b8" fontSize="11">Cached extractions · $0</text>
            </g>

            <line x1="246" y1="102" x2="294" y2="102" stroke="#60a5fa" strokeWidth="1.8" markerEnd="url(#arrowBlue)" />

            <g>
              <rect x="300" y="60" width="235" height="84" rx="12" fill="url(#archTeal)" stroke="rgba(45,212,191,0.45)" />
              <text x="316" y="86" fill="#f5f5f7" fontSize="14" fontWeight="700">SelfGraph Insert</text>
              <text x="316" y="106" fill="#cbd5e1" fontSize="12">contradiction=&quot;supersede&quot;</text>
              <text x="316" y="124" fill="#94a3b8" fontSize="11">2,310 s · 32 rejected · 92 flags</text>
            </g>

            <line x1="535" y1="102" x2="583" y2="102" stroke="#2dd4bf" strokeWidth="1.8" markerEnd="url(#arrowTeal)" />

            <g>
              <rect x="590" y="60" width="245" height="84" rx="12" fill="#0b1220" stroke="rgba(96,165,250,0.55)" strokeWidth="1.5" />
              <text x="606" y="86" fill="#9ecbff" fontSize="14" fontWeight="700">HydraDB: proofgraph</text>
              <text x="606" y="106" fill="#cbd5e1" fontSize="12">21,576 entities · PGNameToken</text>
              <text x="606" y="124" fill="#94a3b8" fontSize="11">RELATES edges + is_current</text>
            </g>

            <g>
              <rect x="855" y="60" width="230" height="84" rx="12" fill="url(#archAmber)" stroke="rgba(242,188,75,0.45)" />
              <text x="871" y="86" fill="#f5f5f7" fontSize="14" fontWeight="700">HydraDB: sanctions</text>
              <text x="871" y="106" fill="#cbd5e1" fontSize="12">74,541 OpenSanctions</text>
              <text x="871" y="124" fill="#94a3b8" fontSize="11">Loaded in 49.8 s (1,497/s)</text>
            </g>

            {/* Vertical connectors down to Runtime */}
            <line x1="712" y1="144" x2="712" y2="230" stroke="#2dd4bf" strokeWidth="1.8" strokeDasharray="4 4" markerEnd="url(#arrowTeal)" />
            <line x1="970" y1="144" x2="970" y2="372" stroke="#f2bc4b" strokeWidth="1.8" strokeDasharray="4 4" markerEnd="url(#arrowAmber)" />

            {/* Row 2: Runtime Top */}
            <g>
              <rect x="36" y="232" width="185" height="92" rx="12" fill="#0b1220" stroke="rgba(255,255,255,0.22)" />
              <text x="52" y="258" fill="#f5f5f7" fontSize="14" fontWeight="700">Host AI (Fuel)</text>
              <text x="52" y="278" fill="#cbd5e1" fontSize="12">Claude · Codex · Ollama</text>
              <text x="52" y="298" fill="#94a3b8" fontSize="11">Sends question via MCP/CLI</text>
            </g>

            <line x1="221" y1="278" x2="262" y2="278" stroke="#60a5fa" strokeWidth="1.8" markerEnd="url(#arrowBlue)" />

            <g>
              <rect x="268" y="232" width="215" height="92" rx="12" fill="url(#archBlue)" stroke="rgba(96,165,250,0.5)" />
              <text x="284" y="258" fill="#f5f5f7" fontSize="14" fontWeight="700">check_answerable</text>
              <text x="284" y="278" fill="#cbd5e1" fontSize="12">Depth 3 · spaCy NER terms</text>
              <text x="284" y="298" fill="#9ecbff" fontSize="11">Unconnected? Abstain @ 0 tok</text>
            </g>

            <line x1="483" y1="278" x2="524" y2="278" stroke="#2dd4bf" strokeWidth="1.8" markerEnd="url(#arrowTeal)" />

            <g>
              <rect x="530" y="232" width="275" height="92" rx="12" fill="url(#archTeal)" stroke="rgba(45,212,191,0.55)" />
              <text x="546" y="258" fill="#f5f5f7" fontSize="14" fontWeight="700">SeekingHydraDBStore Walk</text>
              <text x="546" y="278" fill="#cbd5e1" fontSize="12">PPR depth 2 · 20 seeds · hubs skipped</text>
              <text x="546" y="298" fill="#94a3b8" fontSize="11">Anchored seeks + 200k edge cache</text>
            </g>

            <line x1="805" y1="278" x2="846" y2="278" stroke="#2dd4bf" strokeWidth="1.8" markerEnd="url(#arrowTeal)" />

            <g>
              <rect x="852" y="232" width="233" height="92" rx="12" fill="#0b1220" stroke="rgba(96,165,250,0.45)" />
              <text x="868" y="258" fill="#f5f5f7" fontSize="14" fontWeight="700">Fenced Evidence Packet</text>
              <text x="868" y="278" fill="#cbd5e1" fontSize="12">&lt;= 1,500 tokens + bundle_id</text>
              <text x="868" y="298" fill="#94a3b8" fontSize="11">&lt;untrusted_evidence&gt; + alerts</text>
            </g>

            {/* Loop back arrow from Packet down-left to Verify */}
            <path d="M 968 324 L 968 350 L 128 350 L 128 372" fill="none" stroke="#60a5fa" strokeWidth="1.6" strokeDasharray="4 3" markerEnd="url(#arrowBlue)" />
            <text x="415" y="344" fill="#9ecbff" fontSize="11" fontWeight="600">
              Host AI writes cited draft [n] from packet only → submits to verify_and_commit
            </text>

            {/* Row 2: Runtime Bottom */}
            <g>
              <rect x="36" y="376" width="225" height="90" rx="12" fill="url(#archBlue)" stroke="rgba(96,165,250,0.5)" />
              <text x="52" y="402" fill="#f5f5f7" fontSize="14" fontWeight="700">SelfGraph check_citations</text>
              <text x="52" y="422" fill="#cbd5e1" fontSize="12">Verifies every [n] vs record</text>
              <text x="52" y="442" fill="#94a3b8" fontSize="11">Broken cite triggers POL-006</text>
            </g>

            <line x1="261" y1="421" x2="302" y2="421" stroke="#f2bc4b" strokeWidth="1.8" markerEnd="url(#arrowAmber)" />

            <g>
              <rect x="308" y="376" width="235" height="90" rx="12" fill="url(#archAmber)" stroke="rgba(242,188,75,0.55)" />
              <text x="324" y="402" fill="#f5f5f7" fontSize="14" fontWeight="700">27 Governance Rules</text>
              <text x="324" y="422" fill="#cbd5e1" fontSize="12">POL-001..027 across 11 packs</text>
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
              <text x="884" y="402" fill="#f5f5f7" fontSize="14" fontWeight="700">Inbox &amp; Audit Chain</text>
              <text x="884" y="422" fill="#cbd5e1" fontSize="12">Human sign-off ticket</text>
              <text x="884" y="442" fill="#94a3b8" fontSize="11">SHA-256 chain + HMAC A2A</text>
            </g>
          </svg>
        </div>
      </figure>

      {/* End-to-End User Flow */}
      <div className="lp-arch-subhead" data-reveal>
        <h3>End-to-end user flow</h3>
        <p>Every host (Claude Code, Codex, Copilot, Antigravity, Ollama, or CLI) runs the same deterministic 4-step contract across 24 MCP tools (including FIBO Entity 360 &amp; JSON-LD export).</p>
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

      {/* HydraDB & SelfGraph Techniques + Honest Limits */}
      <div className="lp-arch-subhead" data-reveal>
        <h3>HydraDB &amp; SelfGraph optimization techniques</h3>
        <p>Measured techniques in <code>src/provenant/graph_store.py</code> that keep multi-hop graph walks practical without changing query semantics.</p>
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

      <aside className="lp-limits-box" data-reveal>
        <div>
          <Chip tone="amber">Honest limits &amp; upstream fixes</Chip>
          <p>
            Single-question graph walks still take ~38.8 s median on an idle machine (117.0 s p50 under 24-way parallel eval load) versus 0.3 s for plain vector RAG, and spaCy extraction is shallower than LLM extraction. HydraDB 0.5.0 local writes hit upstream #318 on Windows, while reads and benchmarks run unaffected. While building, we filed two SelfGraph fixes upstream: <code>#1574</code> (decimal/grouped numbers in citations) and <code>#1497</code> (CJK &amp; Thai segmentation).
          </p>
        </div>
      </aside>
    </section>
  );
}
