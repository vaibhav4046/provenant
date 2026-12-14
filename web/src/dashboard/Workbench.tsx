import { useState, type FormEvent } from "react";
import { api } from "../api";
import { TYPE_LABEL } from "../metrics";
import type { CompareTokens, EvidenceResult, Mode } from "../types";
import { ErrorNote, Loading, useApi } from "../ui";
import { CommitPanel } from "./CommitPanel";
import { CompareView } from "./CompareView";
import { EvidenceView } from "./EvidenceView";

type Cmp = { data?: CompareTokens; error?: string } | null;

export function Workbench({ mode, onAudit }: { mode: Mode; onAudit: () => void }) {
  const presets = useApi(api.presets);
  const voices = useApi(api.voices);
  const [query, setQuery] = useState("");
  const [reference, setReference] = useState<string | null>(null);
  const [voice, setVoice] = useState("cro_direct");
  const [compare, setCompare] = useState(false);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [result, setResult] = useState<EvidenceResult | null>(null);
  const [cmp, setCmp] = useState<Cmp>(null);

  async function ask(q: string) {
    if (!q.trim() || busy) return;
    setBusy(true);
    setError(null);
    setResult(null);
    setCmp(null);
    const cmpJob = compare
      ? api.compareTokens(q).then(
          (data) => setCmp({ data }),
          (e: Error) => setCmp({ error: e.message }),
        )
      : Promise.resolve();
    try {
      setResult(await api.evidence(q, mode, voice));
      onAudit();
    } catch (e) {
      setError((e as Error).message);
    } finally {
      await cmpJob;
      setBusy(false);
    }
  }

  function submit(e: FormEvent) {
    e.preventDefault();
    ask(query);
  }

  const voiceList = voices.data ? Object.entries(voices.data) : [];

  return (
    <div className="workbench">
      <section className="panel glass ask" aria-labelledby="ask-title">
        <h2 id="ask-title">Ask a risk question</h2>
        <form onSubmit={submit} className="ask-form">
          <label htmlFor="q" className="field-label">
            Your question
          </label>
          <textarea
            id="q"
            rows={3}
            value={query}
            maxLength={2000}
            placeholder="Who leads the company now, and did that change after the acquisition?"
            onChange={(e) => {
              setQuery(e.target.value);
              setReference(null);
            }}
            onKeyDown={(e) => {
              if (e.key === "Enter" && (e.metaKey || e.ctrlKey)) ask(query);
            }}
          />
          <div className="ask-row">
            <label className="inline-field">
              Writing style
              <select value={voice} onChange={(e) => setVoice(e.target.value)} disabled={!voiceList.length}>
                {voiceList.length === 0 && <option value="cro_direct">cro_direct</option>}
                {voiceList.map(([id, v]) => (
                  <option key={id} value={id}>
                    {v.name}
                  </option>
                ))}
              </select>
            </label>
            <label className="check">
              <input type="checkbox" checked={compare} onChange={(e) => setCompare(e.target.checked)} />
              Compare with vector search
            </label>
            <button type="submit" className="btn btn-primary" disabled={busy || !query.trim()}>
              {busy ? "Gathering evidence…" : "Ask"}
            </button>
          </div>
          {voices.error && <p className="fine">Writing styles unavailable: {voices.error}</p>}
        </form>

        <div className="presets">
          <h3 className="sub">Try a real benchmark question</h3>
          {presets.loading && !presets.data && <Loading label="Loading questions" />}
          {presets.error && <p className="fine">Sample questions unavailable: {presets.error}</p>}
          {presets.data?.length === 0 && <p className="fine">No sample questions yet. They appear after the benchmark has run.</p>}
          <ul>
            {presets.data?.map((p) => (
              <li key={p.qid}>
                <button
                  type="button"
                  className="preset"
                  disabled={busy}
                  onClick={() => {
                    setQuery(p.query);
                    setReference(p.reference_answer);
                    ask(p.query);
                  }}
                >
                  <span className="preset-type">{TYPE_LABEL[p.question_type] ?? p.question_type}</span>
                  <span className="preset-q">{p.query}</span>
                </button>
              </li>
            ))}
          </ul>
        </div>
      </section>

      <div className="results" aria-live="polite">
        {busy && <Loading label="Gathering evidence" />}
        {error && <ErrorNote message={error} onRetry={() => ask(query)} />}
        {reference && result && (
          <p className="reference">
            <span className="field-label">Expected answer</span> {reference}
          </p>
        )}
        {!result && !busy && !error && (
          <p className="state state-empty">
            Ask a question or pick a sample. Provenant first checks that the evidence exists, then returns numbered
            evidence your AI must cite.
          </p>
        )}
        {result && <EvidenceView r={result} />}
        {cmp && <CompareView data={cmp.data} error={cmp.error} />}
        {result?.status === "READY_FOR_HOST_SYNTHESIS" && (
          <CommitPanel key={result.bundle_id} bundleId={result.bundle_id} onAudit={onAudit} />
        )}
      </div>
    </div>
  );
}
