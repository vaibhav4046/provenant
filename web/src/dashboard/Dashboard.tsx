import { useState } from "react";
import { api } from "../api";
import { ProvenantMark } from "../landing/logos";
import type { Mode } from "../types";
import { useApi } from "../ui";
import { Activity } from "./Activity";
import { Inbox } from "./Inbox";
import { StatusGlyph } from "./kit";
import { Memory } from "./Memory";
import { Policies } from "./Policies";
import { Today } from "./Today";
import { useWaiting } from "./waiting";
import { Workbench } from "./Workbench";

export type Section = "today" | "activity" | "ask" | "inbox" | "sources" | "rules";

export const NAV: { id: Section; label: string; hint: string }[] = [
  { id: "today", label: "Today", hint: "What needs you" },
  { id: "activity", label: "Activity", hint: "Everything that runs" },
  { id: "ask", label: "Ask", hint: "Ask, check, record" },
  { id: "inbox", label: "Needs your OK", hint: "Answers waiting for you" },
  { id: "sources", label: "Notes and sources", hint: "What Provenant knows" },
  { id: "rules", label: "Risk rules", hint: "What every answer must pass" },
];

// The UI always takes the fast path: low-risk answers clear on their own, risky ones wait for a person.
const MODE: Mode = "turbo";

/** Three calm node-and-edge glyphs: graph, decision records, and answers waiting for you. Hover says it in words. */
function StatusChips({ refreshKey }: { refreshKey: number }) {
  const health = useApi(api.health);
  const audit = useApi(api.audit, refreshKey);
  const { n, label } = useWaiting(refreshKey);
  const graphUp = health.data?.hydradb_ready;
  return (
    <div className="dash-status" aria-label="System status">
      {health.data || health.error ? (
        <StatusGlyph
          state={graphUp ? "ok" : "off"}
          tip={graphUp ? "Knowledge graph online: answers can be checked." : "Knowledge graph offline: new answers cannot be checked right now."}
        />
      ) : null}
      {(audit.data || audit.error) && (
        <StatusGlyph
          state={audit.data?.ok ? "ok" : "off"}
          tip={
            audit.data?.ok
              ? "Decision records intact: nothing was changed after the fact."
              : audit.data
                ? "A decision record was changed after the fact. Open Risk rules or the audit export to check."
                : "Decision records could not be checked."
          }
        />
      )}
      {n !== undefined && (
        <StatusGlyph
          state={n > 0 ? "alert" : "ok"}
          href="#/dashboard/inbox"
          tip={n > 0 ? `${label} answers wait for your OK.` : "Nothing waits for your OK."}
        >
          {n > 0 && <span className="glyph-count num">{label}</span>}
        </StatusGlyph>
      )}
    </div>
  );
}

export function Dashboard({ section }: { section: Section }) {
  // Bumped after anything that writes a record or a decision, so the chips refresh.
  const [statusKey, setStatusKey] = useState(0);
  const bump = () => setStatusKey((k) => k + 1);
  const current = NAV.find((n) => n.id === section)!;

  return (
    <div className="dash">
      <a className="skip" href="#dash-main" onClick={(e) => (e.preventDefault(), document.getElementById("dash-main")?.focus())}>
        Skip to content
      </a>
      <nav className="rail glass" aria-label="Dashboard">
        <a className="brand" href="#/">
          <ProvenantMark />
          <span>Provenant</span>
        </a>
        <ul>
          {NAV.map((n) => (
            <li key={n.id}>
              <a href={`#/dashboard/${n.id}`} aria-current={n.id === section ? "page" : undefined} className="rail-link">
                <span className="rail-label">{n.label}</span>
                <span className="rail-hint">{n.hint}</span>
              </a>
            </li>
          ))}
        </ul>
        <p className="rail-foot">Your AI writes. Provenant checks.</p>
      </nav>

      <div className="dash-col">
        <header className="dash-head">
          <h1 className="dash-title">{current.label}</h1>
          <StatusChips refreshKey={statusKey} />
        </header>
        <main id="dash-main" tabIndex={-1} className="dash-main">
          <div key={section} className="view">
            {section === "today" && <Today refreshKey={statusKey} />}
            {section === "activity" && <Activity />}
            {section === "ask" && <Workbench mode={MODE} onAudit={bump} />}
            {section === "inbox" && <Inbox mode={MODE} onAudit={bump} />}
            {section === "sources" && <Memory />}
            {section === "rules" && <Policies />}
          </div>
        </main>
      </div>
    </div>
  );
}
