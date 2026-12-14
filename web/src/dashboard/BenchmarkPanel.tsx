import { useState } from "react";
import { api } from "../api";
import { defaultSplit, EMPTY_BENCH, splitKeys, SYSTEM_LABEL, systemsIn, TYPE_LABEL } from "../metrics";
import type { SystemMetrics } from "../types";
import { Async, Empty, ms, pct, useApi } from "../ui";

type Row = { label: string; get: (s: SystemMetrics) => number | undefined };

const ROWS: Row[] = [
  { label: "Overall accuracy", get: (s) => s.official },
  ...Object.entries(TYPE_LABEL).map(([k, label]) => ({ label, get: (s: SystemMetrics) => s.by_type?.[k]?.official })),
  { label: "Knows when to say no (F1)", get: (s) => s.abstention?.f1 },
  { label: "Citations that check out", get: (s) => s.citations?.integrity_rate },
  { label: "Right source in top 4", get: (s) => s.retrieval?.["hits@4"] },
];

const LABEL_W = 170;
const BAR_W = 470;
const BAR_H = 11;
const BAR_GAP = 4;
const GROUP_GAP = 20;

function Chart({ split }: { split: Record<string, SystemMetrics> }) {
  const systems = systemsIn(split);
  const rows = ROWS.filter((r) => systems.some((s) => r.get(split[s]) !== undefined));
  const groupH = systems.length * (BAR_H + BAR_GAP) - BAR_GAP;
  const height = rows.length * (groupH + GROUP_GAP);
  return (
    <figure className="chart">
      <ul className="chart-key" aria-label="Systems">
        {systems.map((s) => (
          <li key={s} className={s === "provenant_hydradb" ? "is-ours" : ""}>
            <span className="key-swatch" aria-hidden="true" />
            {SYSTEM_LABEL[s] ?? s}
          </li>
        ))}
      </ul>
      <svg viewBox={`0 0 ${LABEL_W + BAR_W + 70} ${height}`} role="img" aria-labelledby="chart-desc" className="chart-svg">
        <desc id="chart-desc">Grouped bars per metric, one bar per system, scale 0 to 100 percent. Exact values in the table below.</desc>
        {[0.25, 0.5, 0.75, 1].map((t) => (
          <line key={t} className="chart-grid" x1={LABEL_W + t * BAR_W} x2={LABEL_W + t * BAR_W} y1={0} y2={height - GROUP_GAP / 2} />
        ))}
        {rows.map((r, ri) => {
          const y0 = ri * (groupH + GROUP_GAP);
          return (
            <g key={r.label}>
              <text className="chart-label" x={0} y={y0 + groupH / 2 + 4}>
                {r.label}
              </text>
              {systems.map((s, si) => {
                const v = r.get(split[s]);
                const y = y0 + si * (BAR_H + BAR_GAP);
                const w = Math.max(0, Math.min(1, v ?? 0)) * BAR_W;
                return (
                  <g key={s} className={`bar ${s === "provenant_hydradb" ? "bar-ours" : `bar-${si}`}`}>
                    <rect x={LABEL_W} y={y} width={BAR_W} height={BAR_H} className="bar-bg" rx={2} />
                    {v !== undefined && <rect x={LABEL_W} y={y} width={w} height={BAR_H} rx={2} className="bar-fill" />}
                    <text className="bar-val" x={LABEL_W + BAR_W + 8} y={y + BAR_H - 1}>
                      {v === undefined ? "n/a" : pct(v)}
                    </text>
                    <title>{`${SYSTEM_LABEL[s] ?? s} · ${r.label}: ${v === undefined ? "not reported" : pct(v)}`}</title>
                  </g>
                );
              })}
            </g>
          );
        })}
      </svg>
    </figure>
  );
}

function Table({ split }: { split: Record<string, SystemMetrics> }) {
  const systems = systemsIn(split);
  const cols: [string, (s: SystemMetrics) => string | undefined][] = [
    ["n", (s) => (s.n === undefined ? undefined : String(s.n))],
    ["Accuracy", (s) => (s.official === undefined ? undefined : pct(s.official))],
    ["EM", (s) => (s.em === undefined ? undefined : pct(s.em))],
    ["F1", (s) => (s.f1 === undefined ? undefined : pct(s.f1))],
    ["Typical", (s) => (s.latency_ms?.p50 === undefined ? undefined : ms(s.latency_ms.p50))],
    ["Slowest 5%", (s) => (s.latency_ms?.p95 === undefined ? undefined : ms(s.latency_ms.p95))],
    ["Prompt tokens", (s) => {
      const t = s.tokens?.prompt_mean ?? s.cost?.prompt_tokens_per_query;
      return t === undefined ? undefined : Math.round(t).toLocaleString("en-US");
    }],
    ["$ / query", (s) => (s.cost?.usd_per_query === undefined ? undefined : `$${s.cost.usd_per_query.toFixed(5)}`)],
  ];
  const shown = cols.filter(([, f]) => systems.some((s) => f(split[s]) !== undefined));
  return (
    <div className="table-wrap">
      <table className="table">
        <thead>
          <tr>
            <th scope="col">System</th>
            {shown.map(([h]) => (
              <th key={h} scope="col" className="r">
                {h}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {systems.map((s) => (
            <tr key={s} className={s === "provenant_hydradb" ? "is-ours" : ""}>
              <th scope="row">{SYSTEM_LABEL[s] ?? s}</th>
              {shown.map(([h, f]) => (
                <td key={h} className="r num">
                  {f(split[s]) ?? "–"}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

export function BenchmarkPanel() {
  const load = useApi(api.metrics);
  const [picked, setPicked] = useState<string | null>(null);
  return (
    <section aria-labelledby="bench-title" className="panel glass">
      <div className="panel-head">
        <h2 id="bench-title">Benchmark: MultiHop-RAG</h2>
        {load.data && splitKeys(load.data).length > 1 && (
          <label className="inline-field">
            Question set
            <select value={picked ?? defaultSplit(load.data)} onChange={(e) => setPicked(e.target.value)}>
              {splitKeys(load.data).map((k) => (
                <option key={k} value={k}>
                  {k}
                </option>
              ))}
            </select>
          </label>
        )}
      </div>
      <Async load={load} label="Loading benchmark">
        {(m) => {
          const key = picked && m.splits?.[picked] ? picked : defaultSplit(m);
          if (!key) return <Empty>{EMPTY_BENCH}</Empty>;
          return (
            <>
              <p className="fine">
                Question set <span className="num">{key}</span>
                {m.meta?.contract?.model && (
                  <>
                    {" "}· writing model <span className="num">{m.meta.contract.model}</span>
                  </>
                )}
                {m.meta?.git_commit && (
                  <>
                    {" "}· commit <span className="num">{m.meta.git_commit}</span>
                  </>
                )}
              </p>
              <Chart split={m.splits![key]} />
              <Table split={m.splits![key]} />
            </>
          );
        }}
      </Async>
    </section>
  );
}
