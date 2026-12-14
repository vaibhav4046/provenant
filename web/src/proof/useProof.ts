// Reads GET /api/proof and turns it into plain chart data. Nothing is made up: a missing piece stays missing and
// the section shows "Measuring now". Shapes are read defensively because the backend is still being finished.
import { useEffect, useState } from "react";

export interface ProofModel {
  system: string;
  model: string;
  fully_correct: number;
  wrong?: number;
  partly_correct?: number;
  halted?: number | string;
  verified_citations?: number;
  tokens_in?: number;
  tokens_out?: number;
  list_price_in_per_mtok?: number;
  list_price_out_per_mtok?: number;
}

export interface ProofPayload {
  ready?: boolean;
  benchmark?: unknown;
  brutal?: Record<string, unknown> | null;
  personas?: unknown;
  models?: ProofModel[] | null;
  updated?: string;
}

export type ProofState = { status: "loading" } | { status: "missing" } | { status: "ok"; data: ProofPayload };

export function useProof(): ProofState {
  const [s, set] = useState<ProofState>({ status: "loading" });
  useEffect(() => {
    const ac = new AbortController();
    // The live API first; the public site has none, so it reads the saved copy of the same numbers.
    const get = (u: string) => fetch(u, { signal: ac.signal }).then((r) => (r.ok ? (r.json() as Promise<ProofPayload>) : Promise.reject(new Error(String(r.status)))));
    get("/api/proof")
      .catch((e: Error) => (e.name === "AbortError" ? Promise.reject(e) : get("/proof.json")))
      .then((data) => set(data && typeof data === "object" ? { status: "ok", data } : { status: "missing" }))
      .catch((e: Error) => e.name !== "AbortError" && set({ status: "missing" }));
    return () => ac.abort();
  }, []);
  return s;
}

// ---------- helpers ----------
type Rec = Record<string, unknown>;
const isRec = (x: unknown): x is Rec => typeof x === "object" && x !== null && !Array.isArray(x);
const numOf = (x: unknown): number | undefined => (typeof x === "number" && Number.isFinite(x) ? x : undefined);

/** "4/10" -> {value: 4, of: 10}; 7 -> {value: 7}. */
export function parseCount(x: unknown): { value: number; of?: number } | undefined {
  const n = numOf(x);
  if (n !== undefined) return { value: n };
  if (typeof x === "string") {
    const m = x.match(/^\s*(\d+(?:\.\d+)?)\s*\/\s*(\d+)\s*$/);
    if (m) return { value: Number(m[1]), of: Number(m[2]) };
  }
  return undefined;
}

/** Wilson 95% interval for a proportion p measured on n questions. */
export function wilson(p: number, n: number): [number, number] {
  const z = 1.96;
  const d = 1 + (z * z) / n;
  const c = p + (z * z) / (2 * n);
  const w = z * Math.sqrt((p * (1 - p)) / n + (z * z) / (4 * n * n));
  return [Math.max(0, (c - w) / d), Math.min(1, (c + w) / d)];
}

// ---------- accuracy by question type ----------
export interface AccCell {
  system: string;
  acc: number;
  lo: number;
  hi: number;
  n?: number;
  /** True when the interval was computed here from the accuracy and n; false when the backend supplied it. */
  computed: boolean;
}
export interface AccRow {
  type: string;
  cells: AccCell[];
}

const SYSTEM_ORDER = ["vector_rag", "vector_rerank_rag", "provenant_hydradb"];

function readInterval(v: Rec): [number, number] | undefined {
  const raw = v.ci95 ?? v.ci_95 ?? v.ci ?? v.interval ?? v.conf_int;
  if (Array.isArray(raw) && raw.length === 2 && raw.every((n) => numOf(n) !== undefined)) return [raw[0] as number, raw[1] as number];
  if (isRec(raw)) {
    const lo = numOf(raw.lo ?? raw.low ?? raw.lower);
    const hi = numOf(raw.hi ?? raw.high ?? raw.upper);
    if (lo !== undefined && hi !== undefined) return [lo, hi];
  }
  return undefined;
}

function readCell(system: string, v: unknown): AccCell | undefined {
  if (!isRec(v)) return undefined;
  let acc = numOf(v.official ?? v.accuracy ?? v.acc ?? v.score);
  if (acc === undefined) return undefined;
  if (acc > 1) acc /= 100;
  const n = numOf(v.n ?? v.count);
  const ci = readInterval(v);
  const [lo, hi] = ci ? (ci[1] > 1 ? [ci[0] / 100, ci[1] / 100] : ci) : n ? wilson(acc, n) : [acc, acc];
  return { system, acc, lo, hi, n, computed: !ci && !!n };
}

/** Finds { question type -> { system -> cell } } in any of the shapes the backend might use. */
function typeTable(b: unknown): Record<string, Record<string, unknown>> | undefined {
  if (!isRec(b)) return undefined;
  const bySystem = (sysMap: Rec): Record<string, Record<string, unknown>> | undefined => {
    const out: Record<string, Record<string, unknown>> = {};
    for (const [sys, v] of Object.entries(sysMap)) {
      const bt = isRec(v) ? v.by_type : undefined;
      if (!isRec(bt)) continue;
      for (const [t, cell] of Object.entries(bt)) (out[t] ??= {})[sys] = cell;
    }
    return Object.keys(out).length ? out : undefined;
  };
  if (isRec(b.by_type)) {
    const first = Object.values(b.by_type)[0];
    if (isRec(first) && Object.values(first).some(isRec)) return b.by_type as Record<string, Record<string, unknown>>;
  }
  if (isRec(b.splits)) {
    const keys = Object.keys(b.splits);
    const key = ["all_2556", "test_2356", "dev_200"].find((k) => keys.includes(k)) ?? keys[0];
    const split = key ? b.splits[key] : undefined;
    if (isRec(split)) return bySystem(split);
  }
  if (isRec(b.systems)) return bySystem(b.systems);
  return bySystem(b);
}

export function accuracyRows(b: unknown): AccRow[] {
  const table = typeTable(b);
  if (!table) return [];
  return Object.entries(table)
    .map(([type, sys]) => ({
      type,
      cells: Object.entries(sys)
        .map(([s, v]) => readCell(s, v))
        .filter((c): c is AccCell => !!c)
        .sort((a, c) => SYSTEM_ORDER.indexOf(a.system) - SYSTEM_ORDER.indexOf(c.system)),
    }))
    .filter((r) => r.cells.length > 0);
}

// ---------- models ----------
export interface ModelRow {
  key: string;
  label: string;
  ours: boolean;
  correct: number;
  wrong?: number;
  halted?: { value: number; of?: number };
  citations?: number;
  costPerQuestion?: number;
}

export interface Models {
  n?: number;
  rows: ModelRow[];
  requiredHalts?: number;
}

const isOurs = (m: ProofModel) => /provenant/i.test(m.system) || /provenant/i.test(m.model);

export function modelRows(p: ProofPayload): Models {
  const list = Array.isArray(p.models) ? p.models.filter((m) => numOf(m?.fully_correct) !== undefined) : [];
  const br = isRec(p.brutal) ? p.brutal : {};
  const n = numOf(br.n) ?? numOf(br.judged) ?? numOf(br.answered) ?? numOf(br.total);
  const rows = list.map<ModelRow>((m) => {
    const cost =
      n && numOf(m.tokens_in) !== undefined && numOf(m.tokens_out) !== undefined && numOf(m.list_price_in_per_mtok) !== undefined && numOf(m.list_price_out_per_mtok) !== undefined
        ? ((m.tokens_in! * m.list_price_in_per_mtok! + m.tokens_out! * m.list_price_out_per_mtok!) / 1e6) / n
        : undefined;
    return {
      key: `${m.system}/${m.model}`,
      label: isOurs(m) ? `${m.model} + Provenant` : `${m.model} alone`,
      ours: isOurs(m),
      correct: m.fully_correct,
      wrong: numOf(m.wrong),
      halted: parseCount(m.halted),
      citations: numOf(m.verified_citations),
      costPerQuestion: cost,
    };
  });
  rows.sort((a, b) => Number(b.ours) - Number(a.ours));
  const requiredHalts = rows.map((r) => r.halted?.of).find((x) => x !== undefined);
  return { n, rows, requiredHalts };
}

export const usd = (x: number) => (x < 0.01 ? `$${x.toFixed(4)}` : `$${x.toFixed(3)}`);
