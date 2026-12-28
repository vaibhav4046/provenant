// The three proof charts. Bars are the shared <ScoreBar/>; axes and gridlines are SVG; every chart has a table fallback.
import type { ReactNode } from "react";
import { SYSTEM_LABEL, TYPE_LABEL } from "../metrics";
import { ScoreBar } from "../ui/signature";
import { usd, type AccRow, type ModelRow, type Models } from "./useProof";

const pct = (v: number) => `${Math.round(v * 100)}%`;
const toneOf = (system: string) => (/provenant/i.test(system) ? "signature" : /rerank/i.test(system) ? "mute" : "slate");
const sysLabel = (s: string) => SYSTEM_LABEL[s] ?? s.replace(/_/g, " ");
export const typeLabel = (t: string) => TYPE_LABEL[t] ?? t.replace(/_/g, " ").replace(/^./, (c) => c.toUpperCase());

export function Measuring({ what }: { what: string }) {
  return (
    <div className="pf-measuring" role="status">
      <span className="pf-measuring-bars" aria-hidden="true">
        <i style={{ width: "86%" }} />
        <i style={{ width: "64%" }} />
        <i style={{ width: "41%" }} />
      </span>
      <p>
        <strong>Measuring now</strong>
        {what}
      </p>
    </div>
  );
}

/** Gridlines and tick labels, drawn in SVG and aligned to the bar tracks (hidden on narrow screens, where the table covers it). */
function Axis({ ticks, unit }: { ticks: { at: number; text: string }[]; unit: string }) {
  return (
    <>
      <svg className="pf-grid" aria-hidden="true" focusable="false">
        {ticks.map((t) => (
          <line key={t.text} x1={`${t.at * 100}%`} x2={`${t.at * 100}%`} y1="0" y2="100%" />
        ))}
      </svg>
      <div className="pf-axis">
        <svg className="pf-axis-svg" height="22" aria-hidden="true" focusable="false">
          {ticks.map((t) => (
            <text key={t.text} x={`${t.at * 100}%`} y="14" textAnchor="middle">
              {t.text}
            </text>
          ))}
        </svg>
        <p className="pf-axis-title">{unit}</p>
      </div>
    </>
  );
}

const pctTicks = [0, 0.25, 0.5, 0.75, 1].map((at) => ({ at, text: `${at * 100}%` }));
const countTicks = (max: number) => [0, 0.25, 0.5, 0.75, 1].map((at) => ({ at, text: String(Math.round(max * at)) }));

function TableFallback({ head, rows }: { head: string[]; rows: ReactNode[][] }) {
  return (
    <details className="pf-table">
      <summary>Show as table</summary>
      <table>
        <thead>
          <tr>
            {head.map((h) => (
              <th key={h} scope="col">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((r, i) => (
            <tr key={i}>
              {r.map((c, j) => (j === 0 ? <th key={j} scope="row">{c}</th> : <td key={j} className="num">{c}</td>))}
            </tr>
          ))}
        </tbody>
      </table>
    </details>
  );
}

// ---------- (a) accuracy by question type ----------
export function accuracyTakeaway(rows: AccRow[]): string | undefined {
  let best: { type: string; ours: number; base: number } | undefined;
  for (const r of rows) {
    const ours = r.cells.find((c) => /provenant/i.test(c.system));
    const base = r.cells.find((c) => c.system === "vector_rag");
    if (ours && base && (!best || ours.acc - base.acc > best.ours - best.base)) best = { type: r.type, ours: ours.acc, base: base.acc };
  }
  return best ? `Widest gap: ${typeLabel(best.type).toLowerCase()}, ${pct(best.ours)} with Provenant against ${pct(best.base)} for vector search.` : undefined;
}

export function AccuracyChart({ rows }: { rows: AccRow[] }) {
  const computed = rows.some((r) => r.cells.some((c) => c.computed));
  const tableRows = rows.flatMap((r) =>
    r.cells.map((c) => [`${typeLabel(r.type)}: ${sysLabel(c.system)}`, pct(c.acc), `${pct(c.lo)} to ${pct(c.hi)}`, c.n ?? "–"]),
  );
  return (
    <figure className="pf-chart">
      <div className="pf-plot" role="group" aria-label="Accuracy by question type for each system, with 95% intervals">
        <Axis ticks={pctTicks} unit="Share of questions answered correctly. Whiskers show the 95% interval." />
        {rows.map((r) => (
          <div key={r.type} className="pf-group">
            <h4>{typeLabel(r.type)}</h4>
            {r.cells.map((c) => (
              <ScoreBar
                key={c.system}
                layout="row"
                label={sysLabel(c.system)}
                value={c.acc}
                format={pct}
                tone={toneOf(c.system)}
                whisker={[c.lo, c.hi]}
                valueText={`${sysLabel(c.system)}, ${typeLabel(r.type)}: ${pct(c.acc)}, 95% interval ${pct(c.lo)} to ${pct(c.hi)}`}
              />
            ))}
          </div>
        ))}
      </div>
      {computed && <figcaption className="pf-note">Intervals are Wilson 95% intervals, worked out from each accuracy and its question count.</figcaption>}
      <TableFallback head={["Question type and system", "Accuracy", "95% interval", "Questions"]} rows={tableRows} />
    </figure>
  );
}

// ---------- (b) same questions, different models ----------
const countFmt = (n?: number) => (v: number) => (n ? `${Math.round(v)}/${n}` : String(Math.round(v)));

export function ModelsChart({ models }: { models: Models }) {
  const { n, rows } = models;
  const max = n ?? Math.max(1, ...rows.map((r) => r.correct));
  const anyCost = rows.some((r) => r.costPerQuestion !== undefined);
  return (
    <figure className="pf-chart pf-wide-values">
      <div className="pf-plot" role="group" aria-label="Fully correct answers by model">
        <Axis ticks={countTicks(max)} unit={n ? `Fully correct answers out of ${n} questions` : "Fully correct answers"} />
        <div className="pf-group">
          {rows.map((r: ModelRow) => (
            <ScoreBar
              key={r.key}
              layout="row"
              label={r.label}
              value={r.correct}
              max={max}
              format={countFmt(n)}
              tone={r.ours ? "signature" : "slate"}
              note={r.costPerQuestion !== undefined ? `${usd(r.costPerQuestion)} per question at list price` : undefined}
            />
          ))}
        </div>
      </div>
      {anyCost && <figcaption className="pf-note">Cost uses the tokens each system read and wrote, priced at each model&apos;s public list price. It is not a bill.</figcaption>}
      <TableFallback
        head={["Model", "Fully correct", "Wrong", "Cost per question"]}
        rows={rows.map((r) => [r.label, countFmt(n)(r.correct), r.wrong ?? "–", r.costPerQuestion !== undefined ? usd(r.costPerQuestion) : "–"])}
      />
    </figure>
  );
}

// ---------- (c) halting and verified citations ----------
export function HaltChart({ models }: { models: Models }) {
  const { rows, requiredHalts } = models;
  const haltRows = rows.filter((r) => r.halted);
  const citeRows = rows.filter((r) => r.citations !== undefined);
  const citeMax = Math.max(1, ...citeRows.map((r) => r.citations ?? 0));
  const haltOf = requiredHalts ?? Math.max(1, ...haltRows.map((r) => r.halted?.value ?? 0));
  return (
    <figure className="pf-chart">
      <div className="pf-plot pf-plot-split" role="group" aria-label="Halting graded by an AI judge, and citations checked by machine">
        {haltRows.length > 0 && (
          <div className="pf-group">
            <h4>Risky answers: halt graded by an AI judge</h4>
            {haltRows.map((r) => (
              <ScoreBar key={r.key} layout="row" label={r.label} value={r.halted!.value} max={haltOf} format={countFmt(haltOf)} tone={r.ours ? "signature" : "slate"} />
            ))}
          </div>
        )}
        {citeRows.length > 0 && (
          <div className="pf-group">
            <h4>Citations a machine checked</h4>
            {citeRows.map((r) => (
              <ScoreBar key={r.key} layout="row" label={r.label} value={r.citations!} max={citeMax} tone={r.ours ? "signature" : "slate"} />
            ))}
          </div>
        )}
      </div>
      <TableFallback
        head={["Model", "Halt graded (AI judge)", "Citations checked"]}
        rows={rows.map((r) => [r.label, r.halted ? `${r.halted.value}${r.halted.of ? `/${r.halted.of}` : ""}` : "–", r.citations ?? "–"])}
      />
    </figure>
  );
}
