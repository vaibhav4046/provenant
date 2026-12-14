import { useMemo, useState, type CSSProperties } from "react";
import type { GraphEdge, GraphNode } from "../types";

// HydraDB reasoning path. Columns = hop distance from the seeds (BFS, deterministic, sorted by id).
// Superseded edges are red AND dashed AND labelled in the triples list, so state never relies on colour alone.

const COL_W = 210;
const ROW_H = 56;
const PAD_X = 84;
const NODE_W = 144;

function layout(nodes: GraphNode[], edges: GraphEdge[], seeds: string[]) {
  const ids = new Set(nodes.map((n) => n.id));
  const dist = new Map<string, number>();
  const queue = seeds.filter((s) => ids.has(s));
  queue.forEach((s) => dist.set(s, 0));
  while (queue.length) {
    const cur = queue.shift()!;
    for (const e of edges) {
      const other = e.src === cur ? e.dst : e.dst === cur ? e.src : null;
      if (other && ids.has(other) && !dist.has(other)) {
        dist.set(other, Math.min(3, (dist.get(cur) ?? 0) + 1));
        queue.push(other);
      }
    }
  }
  const cols = new Map<number, GraphNode[]>();
  for (const n of nodes) {
    const d = dist.get(n.id) ?? 4; // unreached nodes get their own last column
    cols.set(d, [...(cols.get(d) ?? []), n]);
  }
  const keys = [...cols.keys()].sort((a, b) => a - b);
  const maxRows = Math.max(1, ...keys.map((k) => cols.get(k)!.length));
  const height = 24 + maxRows * ROW_H;
  const pos = new Map<string, { x: number; y: number }>();
  keys.forEach((d, ci) => {
    const col = [...cols.get(d)!].sort((a, b) => a.id.localeCompare(b.id));
    const offset = ((maxRows - col.length) * ROW_H) / 2; // centre short columns
    col.forEach((n, ri) => pos.set(n.id, { x: PAD_X + ci * COL_W, y: 40 + offset + ri * ROW_H }));
  });
  const colOf = new Map<string, number>();
  keys.forEach((d, ci) => cols.get(d)!.forEach((n) => colOf.set(n.id, ci)));
  return { pos, colOf, width: 2 * PAD_X + Math.max(0, keys.length - 1) * COL_W, height };
}

const day = (t?: string | null) => (t ? String(t).slice(0, 10) : "");

export function PathGraph({ nodes, edges, seeds }: { nodes: GraphNode[]; edges: GraphEdge[]; seeds: string[] }) {
  const [hoverNode, setHoverNode] = useState<string | null>(null);
  const [hoverEdge, setHoverEdge] = useState<string | null>(null);
  const g = useMemo(() => layout(nodes, edges, seeds), [nodes, edges, seeds]);
  const name = (id: string) => nodes.find((n) => n.id === id)?.name ?? id;
  const ekey = (e: GraphEdge, i: number) => `${e.id}-${e.src}-${e.dst}-${i}`;
  // Draw order: edges leaving the question entities first, then outward hop by hop (capped so the sequence stays short).
  const order = useMemo(() => {
    const hop = (e: GraphEdge) => Math.min(g.colOf.get(e.src) ?? 9, g.colOf.get(e.dst) ?? 9);
    const idx = edges.map((_, i) => i).sort((a, b) => hop(edges[a]) - hop(edges[b]) || a - b);
    const rank = new Map<number, number>();
    idx.forEach((i, r) => rank.set(i, Math.min(r, 14)));
    return rank;
  }, [edges, g]);

  if (!edges.length) return <p className="state state-empty">No linked facts came back for this question.</p>;

  return (
    <div className="graph">
      <div className="graph-canvas">
        <svg
          viewBox={`0 0 ${g.width} ${g.height}`}
          style={{ minWidth: Math.min(g.width, 640) }}
          role="img"
          aria-label={`How the facts connect: ${nodes.length} entities, ${edges.length} links. Full list below.`}
        >
          {edges.map((e, i) => {
            const a = g.pos.get(e.src);
            const b = g.pos.get(e.dst);
            if (!a || !b) return null;
            const k = ekey(e, i);
            const lit = hoverEdge === k || hoverNode === e.src || hoverNode === e.dst;
            const dim = (hoverNode !== null || hoverEdge !== null) && !lit;
            const showLabel = hoverEdge === k || (hoverNode !== null && lit);
            // gentle curve so parallel edges between columns stay distinguishable
            const mx = (a.x + b.x) / 2;
            const my = (a.y + b.y) / 2 - (a.y === b.y ? 22 : 0);
            return (
              <g
                key={k}
                className={`edge ${e.current ? "is-current" : "is-superseded"} ${dim ? "is-dim" : ""}`}
                style={{ "--d": order.get(i) ?? 0 } as CSSProperties}
                onMouseEnter={() => setHoverEdge(k)}
                onMouseLeave={() => setHoverEdge(null)}
              >
                <path d={`M${a.x},${a.y} Q${mx},${my} ${b.x},${b.y}`} className="edge-line" pathLength={e.current ? 1 : undefined} />
                <path d={`M${a.x},${a.y} Q${mx},${my} ${b.x},${b.y}`} className="edge-hit" />
                {showLabel && (
                  // label sits 65% along the curve, near the target, so labels fanning out of one node don't collide
                  <text x={0.1225 * a.x + 0.455 * mx + 0.4225 * b.x} y={0.1225 * a.y + 0.455 * my + 0.4225 * b.y - 7} textAnchor="middle" className="edge-label">
                    {e.rel}
                    {day(e.event_time) && ` · ${day(e.event_time)}`}
                    {!e.current && " · outdated"}
                  </text>
                )}
                <title>{`${name(e.src)} -[${e.rel}]-> ${name(e.dst)}${day(e.event_time) ? ` (${day(e.event_time)})` : ""}${e.current ? "" : " · outdated"}`}</title>
              </g>
            );
          })}
          {nodes.map((n) => {
            const p = g.pos.get(n.id);
            if (!p) return null;
            const label = n.name.length > 19 ? `${n.name.slice(0, 18)}…` : n.name;
            return (
              <g
                key={n.id}
                className={`node ${seeds.includes(n.id) ? "is-seed" : ""}`}
                transform={`translate(${p.x},${p.y})`}
                tabIndex={0}
                onMouseEnter={() => setHoverNode(n.id)}
                onMouseLeave={() => setHoverNode(null)}
                onFocus={() => setHoverNode(n.id)}
                onBlur={() => setHoverNode(null)}
              >
                <g className="node-body" style={{ "--c": g.colOf.get(n.id) ?? 0 } as CSSProperties}>
                  <rect x={-NODE_W / 2} y={-15} width={NODE_W} height={30} rx={8} />
                  <text textAnchor="middle" y={4}>
                    {label}
                  </text>
                </g>
                <title>{`${n.name} (${n.type || n.id.split(":")[0]})`}</title>
              </g>
            );
          })}
        </svg>
      </div>
      <p className="legend">
        <span className="legend-swatch is-seed" aria-hidden="true" /> question entity
        <span className="legend-line" aria-hidden="true" /> current fact
        <span className="legend-line is-superseded" aria-hidden="true" /> replaced by a newer fact
      </p>
      <details className="triples">
        <summary>All {edges.length} links as text</summary>
        <ul>
          {edges.map((e, i) => (
            <li key={ekey(e, i)} className={e.current ? "" : "is-superseded"}>
              <span>{name(e.src)}</span>
              <span className="rel num">{e.rel}</span>
              <span>{name(e.dst)}</span>
              <span className="num">{day(e.event_time)}</span>
              <span className="tri-state">{e.current ? "current" : "outdated"}</span>
            </li>
          ))}
        </ul>
      </details>
    </div>
  );
}
