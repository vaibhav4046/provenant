import { useState, type FormEvent } from "react";
import { api } from "../api";
import { ErrorNote, Skeleton, relTime, useApi } from "../ui";

const SOURCES = [
  { id: "obsidian_folder", label: "Obsidian folder", placeholder: "C:\\Users\\you\\Vault\\Risk" },
  { id: "github_repo", label: "GitHub repo", placeholder: "owner/repo" },
  { id: "policy_file", label: "Policy file", placeholder: "policies/custom/escalation.md" },
];

export function Memory() {
  const tenants = useApi(api.tenants);
  const [tenant, setTenant] = useState("");
  const notes = useApi(() => api.memoryUnified(tenant || undefined), tenant);
  const [query, setQuery] = useState("");
  const [sourceType, setSourceType] = useState(SOURCES[0].id);
  const [target, setTarget] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [started, setStarted] = useState<string | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    setStarted(null);
    try {
      await api.memorySync(sourceType, target.trim());
      setStarted(`Import started for ${target.trim()}. Follow it in Activity.`);
      setTarget("");
      notes.reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const src = SOURCES.find((s) => s.id === sourceType)!;
  const m = notes.data;
  const q = query.trim().toLowerCase();
  const shown = (m?.notes ?? [])
    .filter((n) => !tenant || !n.tenant || n.tenant === tenant)
    .filter((n) => !q || `${n.title} ${n.path}`.toLowerCase().includes(q));

  return (
    <div className="split">
      <section className="panel glass" aria-labelledby="mem-title">
        <div className="panel-head">
          <h2 id="mem-title">What Provenant knows</h2>
          {tenants.data && tenants.data.tenants.length > 0 && (
            <label className="inline-field">
              Whose notes
              <select value={tenant} onChange={(e) => setTenant(e.target.value)}>
                <option value="">Everyone</option>
                {tenants.data.tenants.map((t) => (
                  <option key={t.id} value={t.id}>
                    {t.id} ({t.notes})
                  </option>
                ))}
              </select>
            </label>
          )}
        </div>
        {m && (
          <p className={`sync-line ${m.sync.needs_attention ? "is-attention" : ""}`}>
            {m.sync.needs_attention
              ? `Sync needs a look: ${m.sync.detail}`
              : m.sync.last_pass
                ? `In sync. Last checked ${relTime(m.sync.last_pass)}.`
                : "Not synced yet."}
          </p>
        )}
        {m && m.notes.length > 0 && (
          <label className="filter">
            <span className="sr-only">Search notes</span>
            <input type="search" value={query} placeholder="Search notes" onChange={(e) => setQuery(e.target.value)} />
          </label>
        )}
        {!m && notes.loading && <Skeleton rows={6} label="Loading notes" />}
        {!m && notes.status === 404 && <p className="state state-empty">This server does not share its notes yet. Add a source on the right in the meantime.</p>}
        {!m && notes.error && notes.status !== 404 && <ErrorNote message={`Could not load notes. ${notes.error}`} onRetry={notes.reload} />}
        {m && shown.length === 0 && (
          <p className="state state-empty">{q ? "No notes match that search." : "No notes yet. Add a source to bring your notes in."}</p>
        )}
        {shown.length > 0 && (
          <ul className="notes">
            {shown.slice(0, 200).map((n) => (
              <li key={`${n.source}-${n.tenant}-${n.path}`}>
                <span className="note-title">{n.title}</span>
                <span className={`note-src is-${n.source}`}>{n.source === "vault" ? "Notes vault" : n.source === "graph" ? "Knowledge graph" : n.source}</span>
                <span className="note-path fine" title={n.path}>
                  {n.path}
                </span>
                <span className="fine">{relTime(n.updated)}</span>
              </li>
            ))}
          </ul>
        )}
        {shown.length > 200 && <p className="fine">Showing the first 200. Search to narrow it down.</p>}
      </section>

      <section className="panel glass" aria-labelledby="sync-title">
        <h2 id="sync-title">Add a source</h2>
        <form onSubmit={submit} className="stack-sm">
          <fieldset className="radios">
            <legend className="field-label">Source type</legend>
            {SOURCES.map((s) => (
              <label key={s.id} className="check">
                <input type="radio" name="src" value={s.id} checked={sourceType === s.id} onChange={() => setSourceType(s.id)} />
                {s.label}
              </label>
            ))}
          </fieldset>
          <label htmlFor="target" className="field-label">
            {src.label} path
          </label>
          <input id="target" value={target} maxLength={500} onChange={(e) => setTarget(e.target.value)} placeholder={src.placeholder} />
          <button type="submit" className="btn btn-primary" disabled={busy || !target.trim()}>
            {busy ? "Starting…" : "Start import"}
          </button>
          {error && <ErrorNote message={error} />}
          {started && (
            <p className="state state-ok" role="status">
              {started}
            </p>
          )}
        </form>
      </section>
    </div>
  );
}
