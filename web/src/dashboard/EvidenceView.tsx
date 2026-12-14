import { statusWords } from "../metrics";
import type { EvidenceResult } from "../types";
import { CopyButton, ms, num, Pill, safeUrl } from "../ui";
import { PathGraph } from "./PathGraph";
import { RiskBar, RuleCapsule, useRuleTitles } from "./kit";

/** Scroll to and focus evidence item n (buttons, not #anchors: the hash belongs to the router). */
export function jumpTo(n: number) {
  const el = document.getElementById(`ev-${n}`);
  if (!el) return;
  el.scrollIntoView({ behavior: matchMedia("(prefers-reduced-motion: reduce)").matches ? "auto" : "smooth", block: "center" });
  el.focus({ preventScroll: true });
}

export function CiteButton({ n }: { n: number }) {
  return (
    <button type="button" className="cite" onClick={() => jumpTo(n)} aria-label={`Show evidence ${n}`}>
      {n}
    </button>
  );
}

function reasonText(reason: unknown): string | null {
  if (!reason) return null;
  if (typeof reason === "string") return reason;
  if (typeof reason === "object") {
    const r = reason as { verdict?: string; missing?: string[] };
    const parts = [r.verdict && `check result: ${r.verdict.replace(/_/g, " ")}`, r.missing?.length && `not found: ${r.missing.join(", ")}`];
    return parts.filter(Boolean).join(" · ") || null;
  }
  return null;
}

function TokenBar({ ours, rag, pctCut }: { ours: number; rag: number | null | undefined; pctCut?: number | null }) {
  if (!rag) {
    return (
      <p className="fine">
        Evidence: <span className="num">{num(ours)}</span> tokens. No vector index is loaded, so there is no comparison.
      </p>
    );
  }
  const max = Math.max(ours, rag, 1);
  return (
    <div className="tokenbar" aria-label="Tokens your AI has to read, compared">
      <div className="tokenbar-row is-ours">
        <span>Provenant evidence</span>
        <span className="tokenbar-track">
          <span className="tokenbar-fill" style={{ transform: `scaleX(${ours / max})` }} />
        </span>
        <span className="num">{num(ours)}</span>
      </div>
      <div className="tokenbar-row">
        <span>Vector search context</span>
        <span className="tokenbar-track">
          <span className="tokenbar-fill" style={{ transform: `scaleX(${rag / max})` }} />
        </span>
        <span className="num">{num(rag)}</span>
      </div>
      {pctCut !== null && pctCut !== undefined && (
        <p className="fine">
          <span className="num">{pctCut}%</span> fewer tokens for your AI to read.
        </p>
      )}
    </div>
  );
}

export function EvidenceView({ r }: { r: EvidenceResult }) {
  const ruleTitles = useRuleTitles();
  const flags = r.pre_governance_flags;
  const meta = (
    <span className="fine">
      evidence <span className="num">{r.bundle_id}</span>
      {r.latency_ms !== undefined && (
        <>
          {" "}· <span className="num">{ms(r.latency_ms)}</span>
        </>
      )}
      {r.cache === "hit" && <> · from cache</>}
    </span>
  );

  if (r.status === "ABSTAINED_INSUFFICIENT_EVIDENCE") {
    return (
      <section className="panel glass abstain" aria-labelledby="abstain-title">
        <p className="abstain-zero num" aria-hidden="true">
          0
        </p>
        <div>
          <h2 id="abstain-title">Not enough evidence to answer</h2>
          <p>The evidence is not there, so Provenant says so instead of letting your AI guess. No AI model was called.</p>
          {reasonText(r.reason) && <p className="fine">{reasonText(r.reason)}</p>}
          {meta}
        </div>
      </section>
    );
  }

  const graph = r.hydra_graph_path;
  const records = r.records ?? [];
  const packet = typeof r.compact_evidence_packet === "string" ? r.compact_evidence_packet : JSON.stringify(r.compact_evidence_packet ?? "");

  return (
    <section className="panel glass evidence-panel" aria-labelledby="ev-title">
      <div className="panel-head">
        <div>
          <h2 id="ev-title">Evidence ready for your AI</h2>
          {meta}
        </div>
        <CopyButton text={packet} label="Copy evidence for your AI" />
      </div>

      <div className="gov">
        <Pill tone={flags.action === "AUTO_CLEARED" ? "ok" : "warn"}>{statusWords(flags.action)}</Pill>
        <RiskBar tier={flags.risk_tier} />
        {flags.triggered_rules.map((id) => (
          <RuleCapsule key={id} id={id} title={ruleTitles[id]} />
        ))}
        {flags.triggered_rules.length === 0 && <span className="fine">No risk rules triggered.</span>}
      </div>
      {flags.escalation_reasons.length > 0 && (
        <ul className="reasons">
          {flags.escalation_reasons.map((x) => (
            <li key={x}>{x}</li>
          ))}
        </ul>
      )}

      {(r.temporal_alerts?.length ?? 0) > 0 && (
        <div className="alerts" role="note">
          <h3 className="sub">Outdated facts on this path</h3>
          <ul>
            {r.temporal_alerts!.map((a) => (
              <li key={a}>{a}</li>
            ))}
          </ul>
        </div>
      )}

      {graph && (
        <>
          <h3 className="sub">How the facts connect</h3>
          <PathGraph nodes={graph.nodes ?? []} edges={graph.edges ?? []} seeds={graph.seeds ?? []} />
        </>
      )}

      <h3 className="sub">Evidence</h3>
      {records.length > 0 && (
        <p className="cite-row">
          Jump to {records.map((x) => <CiteButton key={x.n} n={x.n} />)}
        </p>
      )}
      <ol className="evidence">
        {records.map((x) => (
          <li key={`${x.n}-${x.id}`} id={`ev-${x.n}`} tabIndex={-1}>
            <span className="ev-n num">{x.n}</span>
            <div>
              <p className="ev-meta">
                <span>{x.kind}</span>
                {x.source && <span>{x.source}</span>}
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
      {records.length === 0 && <p className="state state-empty">No evidence came back for this question.</p>}

      <h3 className="sub">How much your AI has to read</h3>
      <TokenBar ours={r.provenant_packet_tokens ?? 0} rag={r.estimated_rag_tokens} pctCut={r.token_reduction_pct} />
    </section>
  );
}
