import { useState, type CSSProperties, type FormEvent } from "react";
import { api } from "../api";
import type { Ticket } from "../types";
import { ErrorNote, safeUrl, shortHash, usePresence } from "../ui";
import { ACTIONS, REVIEWER_KEY, actionOf } from "./decisions";
import { RiskBar, RuleCapsule } from "./kit";

type Props = {
  t: Ticket;
  index?: number;
  onDone: () => void;
  ruleTitles: Record<string, string>;
  selected?: boolean;
  focused?: boolean;
  onToggle?: () => void;
};

/** Rule ids inside backend sentences become their plain titles. */
const plainRules = (text: string, titles: Record<string, string>) => text.replace(/POL-\d{3}/g, (id) => titles[id] ?? id);

export function TicketCard({ t, index = 0, onDone, ruleTitles, selected = false, focused = false, onToggle }: Props) {
  const [open, setOpen] = useState(false);
  const body = usePresence(open, 180);
  const [disposition, setDisposition] = useState<string>(ACTIONS[0].id);
  const [reviewer, setReviewer] = useState(() => localStorage.getItem(REVIEWER_KEY) ?? "");
  const [rationale, setRationale] = useState("");
  const [human, setHuman] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [hash, setHash] = useState<string | null>(null);
  const pending = t.status === "PENDING" && !hash;
  const valid = reviewer.trim() && rationale.trim().length >= 10 && human;
  const panelId = `ticket-${t.id}`;

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      localStorage.setItem(REVIEWER_KEY, reviewer.trim());
      const r = await api.dispose(t.id, { disposition, reviewer_id: reviewer.trim(), rationale: rationale.trim(), human_confirmed: human });
      setHash(r.audit_record_hash);
      onDone();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const d = t.data ?? {};
  return (
    <li
      className={`ticket ${pending ? "is-pending" : ""} ${open ? "is-open" : ""} ${selected ? "is-selected" : ""} ${focused ? "is-focused" : ""}`}
      style={{ "--i": Math.min(index, 8) } as CSSProperties}
    >
      {onToggle && pending && (
        <label className="ticket-check">
          <input type="checkbox" checked={selected} onChange={onToggle} />
          <span className="sr-only">Select: {t.summary}</span>
        </label>
      )}
      <button type="button" id={`row-${t.id}`} className="ticket-head" aria-expanded={open} aria-controls={panelId} onClick={() => setOpen((o) => !o)}>
        <RiskBar tier={t.risk_tier} />
        <span className="ticket-text">
          <span className="ticket-summary">{t.summary}</span>
          {t.rules.length > 0 && <span className="ticket-rules">{t.rules.map((r) => ruleTitles[r] ?? r).join(" · ")}</span>}
        </span>
        <span className="ticket-status">{hash || t.status !== "PENDING" ? "Checked" : "Waiting for a person"}</span>
        <svg className="ticket-chev" viewBox="0 0 16 16" width="14" height="14" aria-hidden="true">
          <path d="M4 6l4 4 4-4" fill="none" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" strokeLinejoin="round" />
        </svg>
      </button>
      {body.mounted && (
        <div id={panelId} className={`ticket-body ${body.closing ? "is-closing" : ""}`}>
          {t.rules.length > 0 && (
            <>
              <h4 className="sub">Why it waits for you</h4>
              <p className="rule-caps">
                {t.rules.map((r) => (
                  <RuleCapsule key={r} id={r} title={ruleTitles[r]} />
                ))}
              </p>
            </>
          )}
          {d.question && (
            <>
              <h4 className="sub">Question</h4>
              <p>{d.question}</p>
            </>
          )}
          {d.draft && (
            <>
              <h4 className="sub">AI draft</h4>
              <blockquote className="draft">{d.draft}</blockquote>
            </>
          )}
          {d.decision?.escalation_reasons && d.decision.escalation_reasons.length > 0 && (
            <ul className="reasons">
              {d.decision.escalation_reasons.map((x) => (
                <li key={x}>{plainRules(x, ruleTitles)}</li>
              ))}
            </ul>
          )}
          {(d.records?.length ?? 0) > 0 && (
            <details className="triples">
              <summary>{d.records!.length} pieces of evidence</summary>
              <ol className="evidence compact">
                {d.records!.map((x) => (
                  <li key={`${x.n}-${x.id}`}>
                    <span className="ev-n num">{x.n}</span>
                    <div>
                      <p className="ev-meta">
                        <span>{x.kind}</span>
                        {x.published_at && <span className="num">{x.published_at.slice(0, 10)}</span>}
                        {safeUrl(x.url) && (
                          <a href={safeUrl(x.url)} target="_blank" rel="noopener noreferrer">
                            Open source
                          </a>
                        )}
                      </p>
                      <p className="ev-text">{x.text}</p>
                    </div>
                  </li>
                ))}
              </ol>
            </details>
          )}
          {(d.edges?.length ?? 0) > 0 && (
            <details className="triples">
              <summary>{d.edges!.length} linked facts</summary>
              <ul>
                {d.edges!.map((e, i) => (
                  <li key={`${e.id}-${i}`} className={e.current ? "" : "is-superseded"}>
                    <span>{e.src}</span>
                    <span className="rel num">{e.rel}</span>
                    <span>{e.dst}</span>
                    <span className="num">{e.event_time ? String(e.event_time).slice(0, 10) : ""}</span>
                    <span className="tri-state">{e.current ? "current" : "outdated"}</span>
                  </li>
                ))}
              </ul>
            </details>
          )}

          {!pending && (t.disposition || hash) && (
            <p className="decided">
              {t.disposition && (
                <>
                  {actionOf(t.disposition)?.verb ?? t.disposition}, decided by {t.reviewer}: {t.rationale}
                </>
              )}
              {hash && (
                <>
                  Recorded. Audit entry <code className="hash">{shortHash(hash)}</code>
                </>
              )}
            </p>
          )}

          {pending && (
            <form className="dispose" onSubmit={submit}>
              <label className="field-label" htmlFor={`${panelId}-d`}>
                Decision
              </label>
              <select id={`${panelId}-d`} value={disposition} onChange={(e) => setDisposition(e.target.value)}>
                {ACTIONS.map((a) => (
                  <option key={a.id} value={a.id}>
                    {a.verb}
                  </option>
                ))}
              </select>
              <label className="field-label" htmlFor={`${panelId}-r`}>
                Your reviewer ID
              </label>
              <input id={`${panelId}-r`} value={reviewer} maxLength={80} onChange={(e) => setReviewer(e.target.value)} placeholder="j.smith" />
              <label className="field-label" htmlFor={`${panelId}-why`}>
                Reason (at least 10 characters)
              </label>
              <textarea id={`${panelId}-why`} rows={3} maxLength={2000} value={rationale} onChange={(e) => setRationale(e.target.value)} />
              <label className="check">
                <input type="checkbox" checked={human} onChange={(e) => setHuman(e.target.checked)} />I reviewed this myself
              </label>
              {error && <ErrorNote message={error} />}
              <button type="submit" className="btn btn-primary" disabled={busy || !valid}>
                {busy ? "Recording…" : "Record decision"}
              </button>
            </form>
          )}
        </div>
      )}
    </li>
  );
}
