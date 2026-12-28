// About: why Provenant exists. The evidence wall is built only from /evidence.json; the flow and the history come from the project's own notes.
import { useRef } from "react";
import { SiteFooter, SiteHeader } from "../landing/SiteChrome";
import { safeUrl } from "../ui";
import { useReveal } from "../ui/reveal";
import { Chip, NodeGlyph, RiskBar, type RiskLevel } from "../ui/signature";
import { personaView, useEvidence, type Evidence, type EvItem, type Persona } from "./useEvidence";
import "./about.css";

// ---------- evidence wall ----------
const ExtIcon = () => (
  <svg viewBox="0 0 12 12" width="11" height="11" aria-hidden="true">
    <path d="M4 2h6v6M10 2L3 9" fill="none" stroke="currentColor" strokeWidth="1.4" strokeLinecap="round" />
  </svg>
);

function SourceChip({ it }: { it: EvItem }) {
  const url = safeUrl(it.url);
  const text = [it.publisher, it.date].filter(Boolean).join(" · ") || it.source_title || "Source";
  const inner = (
    <>
      <span>{text}</span>
      {url && <ExtIcon />}
    </>
  );
  if (!url) return <span className="ab-source is-plain">{inner}</span>;
  return (
    <a className="ab-source" href={url} target="_blank" rel="noopener noreferrer" title={it.source_title} aria-label={`Source: ${it.source_title ?? text}, ${text} (opens in a new tab)`}>
      {inner}
    </a>
  );
}

function Fact({ it, wide }: { it: EvItem; wide: boolean }) {
  const len = it.figure?.length ?? 0;
  const size = len > 19 ? "is-text" : len > 9 ? "is-long" : "";
  return (
    <li className={`ab-fact ${wide && len <= 9 ? "is-wide" : ""}`} data-reveal>
      {it.figure && <p className={`ab-figure num ${size}`}>{it.figure}</p>}
      {it.claim && <p className="ab-claim">{it.claim}</p>}
      <SourceChip it={it} />
    </li>
  );
}

function Wall({ data }: { data: Evidence }) {
  return (
    <div className="ab-wall">
      {data.sections.map((s) => (
        <section key={s.title} className="ab-group" aria-label={s.title}>
          <h3 data-reveal>{s.title}</h3>
          <ul>
            {s.items.map((it, i) => (
              <Fact key={`${it.claim}${it.figure}${i}`} it={it} wide={i === 0 && s.items.length >= 3} />
            ))}
          </ul>
        </section>
      ))}
    </div>
  );
}

function WallSkeleton() {
  return (
    <div className="ab-wall" role="status">
      <p className="ab-quiet">The evidence is being gathered. Every figure will link to its source.</p>
      <ul className="ab-skel" aria-hidden="true">
        {[0, 1, 2].map((i) => (
          <li key={i}>
            <i style={{ width: "46%" }} />
            <i style={{ width: "88%" }} />
            <i style={{ width: "64%" }} />
          </li>
        ))}
      </ul>
    </div>
  );
}

// ---------- who it is for ----------
const ROLES: Persona[] = [
  { role: "Analyst", provenant_answer: "Gets numbered evidence and a draft whose citations are already checked." },
  { role: "Compliance lead", provenant_answer: "Sees which rule fired and why. Signs risky answers from one inbox." },
  { role: "Chief risk officer", provenant_answer: "Holds a record of each decision that anyone can re-check." },
  { role: "Internal audit", provenant_answer: "Re-checks the record without trusting us. Each entry links to the one before." },
  { role: "IT and security", provenant_answer: "Evidence is fenced as untrusted data. The AI cannot record its own sign-off." },
];

const text = (x: unknown) => (typeof x === "string" && x.trim() ? x.trim() : undefined);
const lines = (x: unknown) => (Array.isArray(x) ? x.filter((t): t is string => typeof t === "string" && t.trim() !== "") : []);

/** Persona from the research file: role, job, daily pain, objections, and how Provenant answers. */
// The research file's own answers for these roles hold internal notes (file paths, "check before you promise"), so the page uses plain product statements instead.
const ANSWER: Record<string, string> = {
  compliance_lead: "Every high or critical finding stays with a person and opens a ticket in the Decision Inbox. Each finding names the rule that fired.",
  cro_cco: "Every run leaves an audit record, and risky answers stop for a person. Provenant supports your controls. It does not claim to make a firm comply with any law.",
  internal_audit: "Each run writes an audit record with its checked citations and rule results. Each record links to the one before, so an edit shows up when you re-check the chain.",
  it_security: "Provenant calls no AI model itself and needs no model key. The graph store listens on the local machine only by default.",
};

function PersonaCard({ p, i }: { p: Persona; i: number }) {
  const role = text(p.role) ?? text(p.name) ?? "Role";
  const asks = lines(p.objections);
  return (
    <li className="ab-persona" data-reveal>
      <NodeGlyph size={30} tone={(["blue", "teal", "amber", "blue", "teal"] as const)[i % 5]} live />
      <h3>{role}</h3>
      {text(p.job) && <p className="ab-persona-job">{text(p.job)}</p>}
      {text(p.daily_pain) && <p>{text(p.daily_pain)}</p>}
      {asks.length > 0 && (
        <ul className="ab-asks" aria-label="Questions this role asks">
          {asks.map((a) => (
            <li key={a}>{a}</li>
          ))}
        </ul>
      )}
      {(ANSWER[String(p.id)] ?? text(p.provenant_answer)) && <p className="ab-persona-answer">{ANSWER[String(p.id)] ?? text(p.provenant_answer)}</p>}
    </li>
  );
}

function Personas({ list }: { list: Persona[] }) {
  return (
    <ul className={`ab-personas ${list.length === 5 ? "is-five" : ""}`}>
      {list.map((p, i) => {
        if (text(p.daily_pain) || text(p.provenant_answer)) return <PersonaCard key={`${text(p.role)}${i}`} p={p} i={i} />;
        const v = personaView(p);
        return (
          <li key={v.name + i} className="ab-persona" data-reveal>
            <NodeGlyph size={30} tone={(["blue", "teal", "amber", "blue", "teal"] as const)[i % 5]} live />
            <h3>{v.name}</h3>
            {v.rows.map((r) => (
              <div key={r.label} className="ab-persona-row">
                {v.rows.length > 1 && <span>{r.label}</span>}
                {r.text.length > 1 ? (
                  <ul>
                    {r.text.map((t) => (
                      <li key={t}>{t}</li>
                    ))}
                  </ul>
                ) : (
                  <p>{r.text[0]}</p>
                )}
              </div>
            ))}
          </li>
        );
      })}
    </ul>
  );
}

// ---------- how we solved it ----------
const FLOW = [
  ["Prepare evidence", "A graph of linked sources gives numbered records. A newer fact marks the older one as replaced."],
  ["Draft", "Your AI writes the answer and cites each record by number."],
  ["Check", "Provenant checks every citation and runs the risk rules."],
  ["Sign", "Risky answers stop. A named person decides."],
  ["Record", "Each decision joins a tamper-evident chain."],
] as const;

const LEVELS: RiskLevel[] = ["low", "medium", "high", "critical"];

function Flow() {
  return (
    <>
      <ol className="ab-flow">
        {FLOW.map(([t, d], i) => (
          <li key={t} data-reveal>
            <span className="ab-flow-node" aria-hidden="true">
              {i + 1}
            </span>
            <h3>{t}</h3>
            <p>{d}</p>
          </li>
        ))}
      </ol>
      <div className="ab-risk" data-reveal>
        <p>
          <strong>One risk scale.</strong> Hover or focus a level to see what it means.
        </p>
        <ul>
          {LEVELS.map((l) => (
            <li key={l}>
              <RiskBar level={l} />
            </li>
          ))}
        </ul>
      </div>
    </>
  );
}

// ---------- how it was built ----------
const HISTORY: { title: string; text: string }[] = [
  { title: "Plain AI already knew the famous cases", text: "Plain Claude Opus and Fable answered 16 of 18 gold questions about well-known 2023 events. So we moved to what plain AI cannot do: mark replaced facts, refuse when evidence is missing, and cite in a way a machine can check. We also test on data a model has never seen." },
  { title: "It was too slow", text: "In a 20-question retrieval probe, a question took 25.3 seconds median cold (29.5 mean, 46.4 p95). Warm repeats took 2.4 seconds median. The retrieved items were identical in all 20." },
  { title: "A city matched a person", text: "The place Austin matched a listed person named Austin and stopped a clean answer. We now screen only people by full name and companies. A regression test covers it." },
  { title: "A hard stop damaged the store", text: "Two state files filled with empty bytes. We wiped and reloaded the store, then moved to atomic writes with tested recovery." },
  { title: "We attacked our own checks", text: "The red-team suite passes 36 of 36. The AI cannot record a decision. A person does that in the dashboard. One limit is known: cutting the end off the audit log needs an outside anchor." },
  { title: "We reported two upstream bugs", text: "While building we filed selfgraph#1496 and selfgraph#1497. We open a fix only after a maintainer agrees." },
  { title: "Our first honest result", text: "On our 60-question analyst test, the gain in plain correctness was not statistically significant. The clear gains were in stopping risky answers and in citations that a machine can check." },
];

function History() {
  return (
    <ol className="ab-history">
      {HISTORY.map((h) => (
        <li key={h.title} data-reveal>
          <h3>{h.title}</h3>
          <p>{h.text}</p>
        </li>
      ))}
    </ol>
  );
}

/** Four short proof sections for the Loom walkthrough. Numbers come from results/metrics.json. */
function LoomProof() {
  const items = [
    {
      id: "ab-problem",
      title: "The problem",
      text: "Flat search finds passages that look similar. It does not join facts across articles. It does not show which fact replaced an old one. When records are missing, a plain AI guesses from memory.",
    },
    {
      id: "ab-cost",
      title: "The cost",
      text: "Risk teams lose hours to manual triage. Screening queues carry over 70 percent false positives. A deep check takes two to eight hours of timeline stitching. Large platforms cost 45,000 to over 125,000 dollars a year.",
    },
    {
      id: "ab-evidence",
      title: "Hard evidence",
      text: "One live test: Claude Opus alone caught 0 of 3 sanctions. Claude Haiku with Provenant caught 3 of 3, opened two tickets, and refused to guess on missing court records. On 609 articles, Hit@4 was 78.8 percent for Provenant, 70.3 percent for reranked search, and 58.6 percent for vector RAG. Plain keyword search scored 80.1 percent, a tie with Provenant. Accuracy was 57.6, 56.8, and 50.6 percent.",
    },
    {
      id: "ab-solution",
      title: "The solution",
      text: "Connect Provenant to the AI you already pay for. HydraDB stores 609 articles as 21,576 linked entities and 74,541 OpenSanctions records. SelfGraph checks the graph before the AI writes, then verifies every [n] citation. Newer facts retire older facts but keep their dates.",
    },
  ];
  return (
    <>
      {items.map((s) => (
        <section key={s.id} id={s.id} className="lp-section ab-sec" aria-labelledby={s.id}>
          <div className="lp-section-head" data-reveal>
            <h2 id={`${s.id}-title`}>{s.title}</h2>
          </div>
          <p className="ab-loom-copy">{s.text}</p>
        </section>
      ))}
    </>
  );
}

export function About() {
  const root = useRef<HTMLDivElement>(null);
  const ev = useEvidence();
  const personas = ev.status === "ok" && ev.data.personas.length ? ev.data.personas : ROLES;
  useReveal(root);
  return (
    <div className="lp" ref={root}>
      <SiteHeader page="about" />
      <main id="main" className="lp-about">
        <header className="ab-hero">
          <h1>Why Provenant exists</h1>
          <p>The problems below come from published sources. Each figure links to where it came from.</p>
        </header>
        <LoomProof />
        <section className="lp-section ab-sec" aria-labelledby="ab-wall">
          <h2 id="ab-wall" className="sr-only">
            The evidence
          </h2>
          {ev.status === "ok" && ev.data.sections.length > 0 ? <Wall data={ev.data} /> : <WallSkeleton />}
        </section>
        <section className="lp-section ab-sec" aria-labelledby="ab-who">
          <div className="lp-section-head" data-reveal>
            <h2 id="ab-who">Who it is for</h2>
            <p>Teams that must show their work to a regulator, a client or an auditor.</p>
          </div>
          <Personas list={personas} />
        </section>
        <section className="lp-section ab-sec" aria-labelledby="ab-how">
          <div className="lp-section-head" data-reveal>
            <h2 id="ab-how">How we solved it</h2>
            <p>Your AI does the writing. Provenant does the proof.</p>
          </div>
          <Flow />
        </section>
        <section className="lp-section ab-sec" aria-labelledby="ab-built">
          <div className="lp-section-head" data-reveal>
            <h2 id="ab-built">How it was built</h2>
            <p>
              What went wrong, and what we changed. <Chip tone="neutral">Notes as of 14 December 2026</Chip>
            </p>
          </div>
          <History />
        </section>
      </main>
      <SiteFooter />
    </div>
  );
}
