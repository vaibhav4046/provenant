import { useState, type FormEvent } from "react";
import { api } from "../api";
import type { CommitResult } from "../types";
import { CopyButton, ErrorNote, shortHash } from "../ui";
import { CiteButton } from "./EvidenceView";
import { RiskBar, RuleCapsule, useRuleTitles } from "./kit";

const VERDICT: Record<string, { title: string; body: string; tone: string }> = {
  AUTO_CLEARED: { title: "Cleared", body: "Citations check out and no risk rule fired. Your AI may proceed.", tone: "ok" },
  HUMAN_APPROVAL_REQUIRED: { title: "Needs a person to sign off", body: "Nothing goes out until a person decides in Needs your OK.", tone: "danger" },
  ABSTAINED_INSUFFICIENT_EVIDENCE: { title: "Not enough evidence", body: "Tell the user there is not enough evidence to answer.", tone: "neutral" },
};

export function CommitPanel({ bundleId, onAudit }: { bundleId: string; onAudit: () => void }) {
  const ruleTitles = useRuleTitles();
  const [draft, setDraft] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [res, setRes] = useState<CommitResult | null>(null);

  async function submit(e: FormEvent) {
    e.preventDefault();
    setBusy(true);
    setError(null);
    try {
      setRes(await api.commit(bundleId, draft));
      onAudit();
    } catch (err) {
      setError((err as Error).message);
    } finally {
      setBusy(false);
    }
  }

  const v = res ? VERDICT[res.decision.action] ?? { title: res.decision.action, body: res.execution_directive, tone: "neutral" } : null;
  const cites = res?.citations;

  return (
    <section className="panel glass" aria-labelledby="commit-title">
      <h2 id="commit-title">Verify your AI's draft</h2>
      <form onSubmit={submit} className="stack-sm">
        <label htmlFor="draft" className="field-label">
          Paste your AI's draft. Cite evidence as [1], [2]…
        </label>
        <textarea
          id="draft"
          rows={5}
          maxLength={8000}
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          placeholder="Acme's CEO is Jane Doe [2], appointed after the 2025 merger [4]."
        />
        <div className="ask-row">
          <span className="fine">Checked against evidence <span className="num">{bundleId}</span>. No AI cost.</span>
          <button type="submit" className="btn btn-primary" disabled={busy || !draft.trim()}>
            {busy ? "Checking…" : "Check and record"}
          </button>
        </div>
      </form>
      {error && <ErrorNote message={error} />}

      {res && v && (
        <div className={`verdict verdict-${v.tone}`} role="status">
          <div className="verdict-head">
            <h3>{v.title}</h3>
            <span className="fine num">{res.execution_directive}</span>
          </div>
          <p>{v.body}</p>
          {res.ticket_id && (
            <p>
              Ticket <span className="num">{res.ticket_id}</span> is waiting in the{" "}
              <a className="link" href="#/dashboard/inbox">
                Needs your OK
              </a>
              .
            </p>
          )}
          <div className="gov">
            <RiskBar tier={res.decision.risk_tier} />
            {res.decision.triggered_rules.map((id) => (
              <RuleCapsule key={id} id={id} title={ruleTitles[id]} />
            ))}
          </div>
          {res.decision.escalation_reasons.length > 0 && (
            <ul className="reasons">
              {res.decision.escalation_reasons.map((x) => (
                <li key={x}>{x}</li>
              ))}
            </ul>
          )}
          {cites && (
            <p className="cite-row">
              Citations {cites.ok ? "verified" : "failed"}
              {(cites.cited?.length ?? 0) > 0 && <> · cited {cites.cited!.map((n) => <CiteButton key={n} n={n} />)}</>}
              {(cites.unknown?.length ?? 0) > 0 && (
                <>
                  {" "}· unknown <span className="num bad">{cites.unknown!.map((n) => `[${n}]`).join(" ")}</span>
                </>
              )}
              {cites.issues && <> · {cites.issues}</>}
            </p>
          )}
          <div className="hash-row">
            <span className="field-label">Audit entry</span>
            <code className="hash" title={res.audit_record_hash}>
              {shortHash(res.audit_record_hash)}
            </code>
            <CopyButton text={res.audit_record_hash} label="Copy hash" />
          </div>
          {res.handoff?.signature && (
            <div className="hash-row">
              <span className="field-label">Signed handoff</span>
              <code className="hash" title={String(res.handoff.signature)}>
                {shortHash(String(res.handoff.signature))}
              </code>
              <CopyButton text={JSON.stringify(res.handoff, null, 2)} label="Copy signed record" />
            </div>
          )}
        </div>
      )}
    </section>
  );
}
