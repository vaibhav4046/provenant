import { useEffect, useState, type FormEvent } from "react";
import { api } from "../api";
import { statusWords } from "../metrics";
import type { BulkResult, Disposition, Mode, TriageResult } from "../types";
import { ErrorNote, Skeleton } from "../ui";
import { BulkBar, ConfirmSheet, draftReady, type BulkDraft } from "./BulkBar";
import { NO_FILTERS, PAGE, REVIEWER_KEY, allMatchingIds, useQueue, type Age, type Filters } from "./decisions";
import { RiskBar, RuleCapsule, useRuleTitles } from "./kit";
import { TicketCard } from "./TicketCard";
import { useWaiting } from "./waiting";

function Triage({ mode, onDone }: { mode: Mode; onDone: () => void }) {
  const ruleTitles = useRuleTitles();
  const [subject, setSubject] = useState("");
  const [context, setContext] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [res, setRes] = useState<TriageResult | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setRes(await api.triage(subject.trim(), context.trim(), mode));
      onDone();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="stack-sm">
      <p className="fine">Paste a name. Alerts with no verified red flag are cleared; the rest join this list.</p>
      <form onSubmit={submit} className="stack-sm">
        <label className="field-label" htmlFor="tri-s">
          Subject
        </label>
        <input id="tri-s" value={subject} maxLength={300} onChange={(e) => setSubject(e.target.value)} placeholder="Company or person name" />
        <label className="field-label" htmlFor="tri-c">
          Alert context (optional)
        </label>
        <textarea id="tri-c" rows={3} maxLength={1500} value={context} onChange={(e) => setContext(e.target.value)} />
        <button type="submit" className="btn btn-primary" disabled={busy || !subject.trim()}>
          {busy ? "Checking…" : "Check alert"}
        </button>
      </form>
      {error && <ErrorNote message={error} />}
      {res && (
        <div className={`verdict ${res.ticket_id ? "verdict-danger" : "verdict-ok"}`} role="status">
          <div className="verdict-head">
            <h3>{statusWords(res.status)}</h3>
            <RiskBar tier={res.risk_tier} />
          </div>
          <p>{res.verdict}</p>
          {res.triggered_rules.length > 0 && (
            <p className="gov">
              {res.triggered_rules.map((r) => (
                <RuleCapsule key={r} id={r} title={ruleTitles[r]} />
              ))}
            </p>
          )}
          {res.ticket_id && (
            <p>
              Added to <a className="link" href="#/dashboard/inbox">Needs your OK</a>. <span className="fine num">{res.ticket_id}</span>
            </p>
          )}
        </div>
      )}
    </div>
  );
}


const RISKS: [string, string][] = [
  ["CRITICAL", "Very high risk"],
  ["HIGH", "High risk"],
  ["MEDIUM", "Medium risk"],
  ["LOW", "Low risk"],
];
const AGES: [Age, string][] = [
  ["any", "Any age"],
  ["1h", "Older than an hour"],
  ["24h", "Older than a day"],
  ["7d", "Older than a week"],
];

const typing = (el: EventTarget | null) => el instanceof HTMLElement && el.closest("input, textarea, select, dialog") !== null;

export function Inbox({ mode, onAudit }: { mode: Mode; onAudit: () => void }) {
  const [filters, setFilters] = useState<Filters>(NO_FILTERS);
  const [qDraft, setQDraft] = useState("");
  const [page, setPage] = useState(0);
  const [key, setKey] = useState(0);
  const load = useQueue(filters, page, key);
  const ruleTitles = useRuleTitles();
  const [selected, setSelected] = useState<Set<string>>(new Set());
  const [focus, setFocus] = useState(-1);
  const [action, setAction] = useState<Disposition | null>(null);
  const [actionIds, setActionIds] = useState<string[]>([]);
  const [draft, setDraft] = useState<BulkDraft>(() => ({ reviewer: localStorage.getItem(REVIEWER_KEY) ?? "", reason: "" }));
  const [allBusy, setAllBusy] = useState(false);
  const [allError, setAllError] = useState<string | null>(null);

  const q = load.data;
  const items = q?.items ?? [];
  const pendingIds = items.filter((t) => t.status === "PENDING").map((t) => t.id);
  const pageAll = pendingIds.length > 0 && pendingIds.every((id) => selected.has(id));

  // Search waits for a pause in typing; any filter change starts again on page 1 with nothing selected.
  useEffect(() => {
    const t = setTimeout(() => setFilters((f) => (f.q === qDraft ? f : { ...f, q: qDraft })), 300);
    return () => clearTimeout(t);
  }, [qDraft]);
  useEffect(() => {
    setPage(0);
    setSelected(new Set());
    setFocus(-1);
  }, [filters]);

  const toggle = (id: string) =>
    setSelected((s) => {
      const n = new Set(s);
      if (n.has(id)) n.delete(id);
      else n.add(id);
      return n;
    });
  const set = (patch: Partial<Filters>) => setFilters((f) => ({ ...f, ...patch }));

  function ask(a: Disposition) {
    if (!selected.size || !draftReady(draft)) return;
    localStorage.setItem(REVIEWER_KEY, draft.reviewer.trim());
    setActionIds([...selected]);
    setAction(a);
  }

  function finished(r: BulkResult) {
    setSelected(new Set(r.failed.map((f) => f.id))); // failures stay selected so they can be retried
    setKey((k) => k + 1);
    onAudit();
  }

  async function selectAllMatching() {
    setAllBusy(true);
    setAllError(null);
    try {
      setSelected(new Set(await allMatchingIds(filters)));
    } catch (e) {
      setAllError((e as Error).message);
    } finally {
      setAllBusy(false);
    }
  }

  // Keyboard: j/k move, x select, a approve, Esc clear. Ignored while typing or while the sheet is open.
  useEffect(() => {
    function onKey(e: KeyboardEvent) {
      if (e.metaKey || e.ctrlKey || e.altKey || typing(e.target) || action) return;
      const k = e.key;
      if (k === "j" || k === "k") {
        e.preventDefault();
        setFocus((f) => {
          const next = Math.max(0, Math.min(items.length - 1, f + (k === "j" ? 1 : -1)));
          document.getElementById(`row-${items[next]?.id}`)?.focus();
          return next;
        });
      } else if (k === "x" && items[focus]?.status === "PENDING") {
        toggle(items[focus].id);
      } else if (k === "a") {
        if (!selected.size && items[focus]?.status === "PENDING") toggle(items[focus].id);
        else ask("APPROVE_RELEASE");
      } else if (k === "Escape") setSelected(new Set());
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  });

  // The legacy list stops at 100; with no filters the exact waiting count comes from /api/activity.
  const exact = useWaiting(key).n;
  const unfiltered = !filters.risk && !filters.rule && !filters.q && filters.age === "any" && filters.status === "PENDING";
  const total = q?.capped && unfiltered && exact !== undefined ? exact : q?.total;
  const pages = total ? Math.ceil(total / PAGE) : 1;
  const ruleOptions = Object.entries(ruleTitles);

  return (
    <div className="stack inbox">
      <section className="panel glass" aria-labelledby="inbox-title">
        <div className="panel-head">
          <h2 id="inbox-title">
            {total === undefined ? "Waiting for your OK" : `${total ?? items.length}${q?.capped && total !== exact ? "+" : ""} ${filters.status === "PENDING" ? "waiting for your OK" : "decisions"}`}
          </h2>
          <div className="seg" role="radiogroup" aria-label="Show">
            {(["PENDING", "ALL"] as const).map((f) => (
              <button key={f} type="button" role="radio" aria-checked={filters.status === f} className="seg-btn" onClick={() => set({ status: f })}>
                {f === "PENDING" ? "Waiting" : "All"}
              </button>
            ))}
          </div>
        </div>

        <div className="filters" role="search">
          <label className="filter">
            <span className="sr-only">Search</span>
            <input type="search" value={qDraft} placeholder="Search names, companies, questions" onChange={(e) => setQDraft(e.target.value)} />
          </label>
          <label className="filter">
            <span className="sr-only">Risk</span>
            <select value={filters.risk} onChange={(e) => set({ risk: e.target.value })}>
              <option value="">Any risk</option>
              {RISKS.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </select>
          </label>
          <label className="filter">
            <span className="sr-only">Rule</span>
            <select value={filters.rule} onChange={(e) => set({ rule: e.target.value })}>
              <option value="">Any rule</option>
              {ruleOptions.map(([id, title]) => (
                <option key={id} value={id}>
                  {title}
                </option>
              ))}
            </select>
          </label>
          <label className="filter">
            <span className="sr-only">Age</span>
            <select value={filters.age} onChange={(e) => set({ age: e.target.value as Age })}>
              {AGES.map(([v, l]) => (
                <option key={v} value={v}>
                  {l}
                </option>
              ))}
            </select>
          </label>
        </div>

        {q && pendingIds.length > 0 && (
          <div className="select-row">
            <label className="check">
              <input
                type="checkbox"
                checked={pageAll}
                ref={(el) => {
                  if (el) el.indeterminate = !pageAll && pendingIds.some((id) => selected.has(id));
                }}
                onChange={() =>
                  setSelected((s) => {
                    const n = new Set(s);
                    pendingIds.forEach((id) => (pageAll ? n.delete(id) : n.add(id)));
                    return n;
                  })
                }
              />
              Select all on this page
            </label>
            {filters.status === "PENDING" && (total === null || (total ?? 0) > pendingIds.length) && (
              <button type="button" className="link" onClick={selectAllMatching} disabled={allBusy}>
                {allBusy ? "Selecting…" : q?.capped ? "Select all loaded (first 100)" : `Select all ${total ?? ""} matching`.replace("  ", " ")}
              </button>
            )}
            <span className="fine kbd-hint" aria-hidden="true">
              j / k move · x select · a approve · Esc clear
            </span>
          </div>
        )}
        {allError && <ErrorNote message={`Could not select everything. ${allError}`} />}

        {load.error && q && <ErrorNote message={load.error} onRetry={load.reload} />}
        {!q && load.loading && <Skeleton rows={6} label="Loading answers" />}
        {!q && load.error && <ErrorNote message={`Could not load the list. ${load.error}`} onRetry={load.reload} />}
        {q && items.length === 0 && (
          <p className="state state-empty">
            {filters.risk || filters.rule || filters.q || filters.age !== "any"
              ? "Nothing matches these filters. Clear one to see more."
              : filters.status === "PENDING"
                ? "Nothing needs your OK. Risky answers will appear here."
                : "No decisions yet. Answers that need a person will appear here."}
          </p>
        )}
        {items.length > 0 && (
          <ul className="tickets">
            {items.map((t, i) => (
              <TicketCard
                key={t.id}
                t={t}
                index={i}
                ruleTitles={ruleTitles}
                selected={selected.has(t.id)}
                focused={i === focus}
                onToggle={() => toggle(t.id)}
                onDone={() => {
                  setKey((k) => k + 1);
                  onAudit();
                }}
              />
            ))}
          </ul>
        )}
        {pages > 1 && (
          <nav className="pager" aria-label="Pages">
            <button type="button" className="btn btn-quiet" disabled={page === 0} onClick={() => setPage((p) => p - 1)}>
              Previous
            </button>
            <span className="fine">
              Page {page + 1} of {pages}
            </span>
            <button type="button" className="btn btn-quiet" disabled={page + 1 >= pages} onClick={() => setPage((p) => p + 1)}>
              Next
            </button>
          </nav>
        )}
      </section>

      <details className="panel glass triage-box">
        <summary>Check a new alert</summary>
        <Triage mode={mode} onDone={() => setKey((k) => k + 1)} />
      </details>

      {selected.size > 0 && (
        <BulkBar count={selected.size} draft={draft} onDraft={setDraft} onAction={ask} onClear={() => setSelected(new Set())} />
      )}
      <ConfirmSheet action={action} ids={actionIds} draft={draft} onClose={() => setAction(null)} onFinished={finished} />
    </div>
  );
}
