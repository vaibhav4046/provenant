import { useState, type ChangeEvent } from "react";
import { api } from "../api";
import type { PolicyRule } from "../types";
import { Async, Empty, ErrorNote, useApi } from "../ui";

const MAX_BYTES = 100_000;

function RuleList({ rules }: { rules: PolicyRule[] }) {
  return (
    <ul className="rules">
      {rules.map((r) => (
        <li key={r.rule_id} className={r.rule_id === "POL-006" ? "is-locked" : ""}>
          <span className={`chip ${r.rule_id === "POL-005" ? "chip-warn" : r.rule_id.startsWith("POL-") ? "chip-danger" : "chip-neutral"}`}>
            {r.rule_id}
          </span>
          <span className="rule-title">{r.title}</span>
          <span className="rule-sev">{r.severity.toLowerCase()}</span>
          {r.rule_id === "POL-006" && !/overrid/i.test(r.title) && <span className="lock">Cannot be overridden</span>}
        </li>
      ))}
    </ul>
  );
}

export function Policies() {
  const load = useApi(api.policies);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [done, setDone] = useState<string | null>(null);

  async function onFile(e: ChangeEvent<HTMLInputElement>) {
    const file = e.target.files?.[0];
    e.target.value = ""; // allow re-selecting the same file
    if (!file) return;
    setError(null);
    setDone(null);
    if (file.size > MAX_BYTES) {
      setError(`${file.name} is over 100 KB. Split it into smaller policy files.`);
      return;
    }
    setBusy(true);
    try {
      const r = await api.uploadPolicy(file.name, await file.text());
      setDone(
        `${r.file}: ${r.rules.length} rule${r.rules.length === 1 ? "" : "s"} loaded${r.changed ? `, rules version now ${r.policy_epoch}` : ", unchanged"}.`,
      );
      load.reload();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="split">
      <section className="panel glass" aria-labelledby="pol-title">
        <h2 id="pol-title">Risk rules</h2>
        <p className="fine">Checked on every answer, before and after your AI writes. Fixed rules, not a model’s opinion.</p>
        <Async load={load} label="Loading policies">
          {(p) => (
            <>
              <h3 className="sub">Built in</h3>
              <RuleList rules={p.builtin} />
              <h3 className="sub">Custom</h3>
              {p.custom.length ? <RuleList rules={p.custom} /> : <Empty>No custom rules yet. Upload a policy file to add some.</Empty>}
              {p.files.length > 0 && (
                <p className="fine">
                  Files: <span className="num">{p.files.join(", ")}</span>
                </p>
              )}
            </>
          )}
        </Async>
      </section>

      <section className="panel glass" aria-labelledby="up-title">
        <h2 id="up-title">Add your own rules</h2>
        <p className="fine">Markdown, text or JSON with a markdown field, up to 100 KB. A file that tries to override POL-006 is rejected.</p>
        <label className={`drop ${busy ? "is-busy" : ""}`}>
          <input type="file" accept=".md,.txt,.json" onChange={onFile} disabled={busy} />
          <span className="drop-title">{busy ? "Uploading…" : "Choose a rules file"}</span>
          <span className="fine">.md · .txt · .json</span>
        </label>
        {error && <ErrorNote message={error} />}
        {done && (
          <p className="state state-ok" role="status">
            {done}
          </p>
        )}
      </section>
    </div>
  );
}
