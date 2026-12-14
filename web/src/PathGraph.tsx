import { useMemo, useState } from "react";
import type { GraphEdge, GraphNode } from "./types";

// HydraDB reasoning path: Entity --[RELATION | event_time]--> Entity.
// Columns = hop distance from the seeds (deterministic layout). Superseded edges are dashed AND labelled,
// so their state never depends on colour alone.

const COL_W = 230;
const ROW_H = 62;
const PAD_X = 80;

export function PathGraph({ nodes, edges, seeds }: { nodes: GraphNode[]; edges: GraphEdge[]; seeds: string[] }) {
  const [hover, setHover] = useState<string | null>(null);

  const layout = useMemo(() => {
    const dist = new Map<string, number>();
    const queue = seeds.filter((s) => nodes.some((n) => n.id === s));
    queue.forEach((s) => dist.set(s, 0));
    while (queue.length) {
      const cur = queue.shift()!;
      for (const e of edges) {
        const other = e.src === cur ? e.dst : e.dst === cur ? e.src : null;
        if (other && !dist.has(other)) {
          dist.set(other, Math.min(3, (dist.get(cur) ?? 0) + 1));
          queue.push(other);
        }
      }
    }
    const cols = new Map<number, GraphNode[]>();
    for (const n of nodes) {
      const d = dist.get(n.id) ?? 3;
      cols.set(d, [...(cols.get(d) ?? []), n]);
    }
    const pos = new Map<string, { x: number; y: number }>();
    let maxRows = 1;
    const keys = [...cols.keys()].sort();
    keys.forEach((d, ci) => {
      const col = cols.get(d)!.sort((a, b) => a.id.localeCompare(b.id));
      maxRows = Math.max(maxRows, col.length);
      col.forEach((n, ri) => pos.set(n.id, { x: PAD_X + ci * COL_W, y: 36 + ri * ROW_H }));
    });
    return { pos, width: 2 * PAD_X + (keys.length - 1) * COL_W, height: 12 + maxRows * ROW_H };
  }, [nodes, edges, seeds]);

  if (!edges.length) return <p className="muted">No typed edges for this answer.</p>;
  const name = (id: string) => nodes.find((n) => n.id === id)?.name ?? id;

  return (
    <>
    <svg className="path" viewBox={`0 0 ${layout.width} ${layout.height}`}
      style={{ maxWidth: layout.width * 1.25 }} role="img" aria-label="Reasoning path from HydraDB">
      {edges.map((e) => {
        const a = layout.pos.get(e.src);
        const b = layout.pos.get(e.dst);
        if (!a || !b) return null;
        const active = hover === null || hover === e.src || hover === e.dst;
        const mx = (a.x + b.x) / 2;
        const my = (a.y + b.y) / 2;
        const date = e.event_time ? String(e.event_time).slice(0, 10) : "";
        return (
          <g key={e.id + e.src + e.dst} className={`edge ${e.current ? "" : "retired"} ${active ? "" : "dim"}`}>
            <line x1={a.x} y1={a.y} x2={b.x} y2={b.y} />
            {hover !== null && active && <text x={mx} y={my - 5} textAnchor="middle" className="edge-label">
              {e.rel}
              {date && ` · ${date}`}
              {!e.current && " · superseded"}
            </text>}
            <title>{`${e.src} -[${e.rel}]-> ${e.dst}${date ? ` (event_time ${date})` : ""}${e.current ? "" : " — superseded"}`}</title>
          </g>
        );
      })}
      {nodes.map((n) => {
        const p = layout.pos.get(n.id);
        if (!p) return null;
        return (
          <g
            key={n.id}
            className={`node ${seeds.includes(n.id) ? "seed" : ""}`}
            transform={`translate(${p.x},${p.y})`}
            onMouseEnter={() => setHover(n.id)}
            onMouseLeave={() => setHover(null)}
          >
            <rect x={-70} y={-14} width={140} height={28} rx={4} />
            <text textAnchor="middle" y={4}>
              {n.name.length > 18 ? `${n.name.slice(0, 17)}…` : n.name}
            </text>
            <title>{`${n.name} (${n.type || n.id.split(":")[0]})\n${n.id}`}</title>
          </g>
        );
      })}
    </svg>
    <ul className="triples">
      {edges.map((e) => (
        <li key={`t-${e.id}-${e.src}-${e.dst}`} className={e.current ? "" : "retired"}>
          <span>{name(e.src)}</span>
          <span className="rel">
            <span className="arrow" /> {e.rel}
          </span>
          <span>{name(e.dst)}</span>
          <span className="num muted">{e.event_time ? String(e.event_time).slice(0, 10) : ""}</span>
          <span className="state">{e.current ? "current" : "superseded"}</span>
        </li>
      ))}
    </ul>
    </>
  );
}
