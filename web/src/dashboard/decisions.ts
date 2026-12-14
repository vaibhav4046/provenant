import { api } from "../api";
import type { BulkResult, Disposition, Ticket } from "../types";
import { useApi } from "../ui";

export const PAGE = 50;
export const REVIEWER_KEY = "provenant.reviewer";

export const ACTIONS: { id: Disposition; verb: string; past: string }[] = [
  { id: "APPROVE_RELEASE", verb: "Approve", past: "approved" },
  { id: "CLOSE_FALSE_POSITIVE", verb: "Close as false alarm", past: "closed as false alarms" },
  { id: "ENHANCED_MONITORING", verb: "Keep watching", past: "set to keep watching" },
  { id: "ESCALATE_REGULATORY_LEGAL", verb: "Escalate", past: "escalated" },
  { id: "REJECT_OR_EXIT", verb: "Reject", past: "rejected" },
];
export const actionOf = (id: string) => ACTIONS.find((a) => a.id === id);

export type Age = "any" | "1h" | "24h" | "7d";
export interface Filters {
  status: "PENDING" | "ALL";
  risk: string;
  rule: string;
  q: string;
  age: Age;
}
export const NO_FILTERS: Filters = { status: "PENDING", risk: "", rule: "", q: "", age: "any" };

const AGE_S: Record<Age, number> = { any: 0, "1h": 3600, "24h": 86400, "7d": 604800 };
const ageOk = (age: Age) => (t: Ticket) => !AGE_S[age] || (t.created !== undefined && Date.now() / 1000 - t.created >= AGE_S[age]);

/** Client-side match, used when the server returns the legacy unfiltered list. */
function matches(f: Filters) {
  const q = f.q.trim().toLowerCase();
  return (t: Ticket) =>
    (!f.risk || t.risk_tier === f.risk) &&
    (!f.rule || t.rules.includes(f.rule)) &&
    (!q || `${t.summary} ${t.data?.question ?? ""}`.toLowerCase().includes(q)) &&
    ageOk(f.age)(t);
}

export interface Queue {
  items: Ticket[];
  /** Matching total, or null when unknown (server paging plus an age filter only checked on this page). */
  total: number | null;
  /** The server sent its 100-row legacy list, so totals may be cut off. */
  capped: boolean;
  server: boolean;
}

async function loadQueue(f: Filters, page: number): Promise<Queue> {
  const r = await api.decisionPage({
    status: f.status,
    risk: f.risk,
    rule: f.rule,
    q: f.q.trim(),
    limit: PAGE,
    offset: page * PAGE,
  });
  if ("items" in r) {
    const items = r.items.filter(ageOk(f.age));
    return { items, total: f.age === "any" ? r.total : null, capped: false, server: true };
  }
  const all = r.tickets.filter(matches(f));
  return { items: all.slice(page * PAGE, (page + 1) * PAGE), total: all.length, capped: r.tickets.length >= 100, server: false };
}

export function useQueue(f: Filters, page: number, key: number) {
  return useApi(() => loadQueue(f, page), JSON.stringify([f, page, key]));
}

/** Every id that matches the filters (all pages). */
export async function allMatchingIds(f: Filters): Promise<string[]> {
  const first = await api.decisionPage({ status: f.status, risk: f.risk, rule: f.rule, q: f.q.trim(), limit: 1, offset: 0 });
  if (!("items" in first)) return first.tickets.filter(matches(f)).map((t) => t.id);
  const all = await api.decisionPage({ status: f.status, risk: f.risk, rule: f.rule, q: f.q.trim(), limit: Math.max(1, first.total), offset: 0 });
  return ("items" in all ? all.items : all.tickets).filter(ageOk(f.age)).map((t) => t.id);
}

/**
 * Records one audited decision for every id. Uses POST /api/decisions/bulk; a server without it gets the
 * same audited single decisions one by one. Never optimistic: the caller shows progress, then this result.
 */
export async function decideMany(
  ids: string[],
  disposition: Disposition,
  reviewer: string,
  rationale: string,
  onProgress: (done: number, total: number) => void,
): Promise<BulkResult> {
  const body = { disposition, reviewer_id: reviewer, rationale, human_confirmed: true as const };
  try {
    return await api.bulkDecide({ ids, ...body });
  } catch (e) {
    if ((e as { status?: number }).status !== 404) throw e;
  }
  const failed: BulkResult["failed"] = [];
  let done = 0;
  for (const [i, id] of ids.entries()) {
    try {
      await api.dispose(id, body);
      done++;
    } catch (e) {
      failed.push({ id, error: (e as Error).message });
    }
    onProgress(i + 1, ids.length);
  }
  return { done, failed };
}

/** "48 approved, 2 failed: <first reason>". */
export function summarise(r: BulkResult, past: string): string {
  const ok = `${r.done} ${past}`;
  if (!r.failed.length) return `${ok}.`;
  const reasons = [...new Set(r.failed.map((f) => f.error))];
  return `${ok}, ${r.failed.length} failed: ${reasons[0]}${reasons.length > 1 ? ` (and ${reasons.length - 1} other reason${reasons.length > 2 ? "s" : ""})` : ""}.`;
}
