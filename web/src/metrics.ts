import type { Metrics, SystemMetrics } from "./types";

export const SYSTEMS = ["vector_rag", "vector_rerank_rag", "provenant_hydradb"] as const;
export const SYSTEM_LABEL: Record<string, string> = {
  vector_rag: "Vector search",
  vector_rerank_rag: "Vector search + rerank",
  provenant_hydradb: "Provenant",
};
export const TYPE_LABEL: Record<string, string> = {
  inference_query: "Connect-the-dots",
  comparison_query: "Comparison",
  temporal_query: "Change over time",
  null_query: "Trick question (no answer)",
};

/** Plain words for backend status codes; unknown codes fall back to lower-case words. */
const STATUS_WORDS: Record<string, string> = {
  READY_FOR_HOST_SYNTHESIS: "Evidence ready",
  HUMAN_APPROVAL_REQUIRED: "Needs sign-off",
  AUTO_CLEARED: "Checked",
  CLEARED: "Checked",
  ABSTAINED_INSUFFICIENT_EVIDENCE: "Not enough evidence",
  PENDING: "Waiting for a person",
  OK: "Done",
};
export const statusWords = (code: string) => {
  if (STATUS_WORDS[code]) return STATUS_WORDS[code];
  const w = code.replace(/_/g, " ").toLowerCase();
  return w.charAt(0).toUpperCase() + w.slice(1);
};
/** "CRITICAL" -> "Critical risk". */
export const riskWords = (tier?: string | null) => (tier ? `${tier.charAt(0)}${tier.slice(1).toLowerCase()} risk` : "");

export const EMPTY_BENCH = "The benchmark is still running. Results appear here as soon as it finishes.";

export function splitKeys(m?: Metrics | null): string[] {
  return Object.keys(m?.splits ?? {}).filter((k) => Object.keys(m!.splits![k] ?? {}).length > 0);
}

/** Preferred split for headline numbers: the largest named split present, else the first one. */
export function defaultSplit(m?: Metrics | null): string | undefined {
  const keys = splitKeys(m);
  return ["all_2556", "test_2356", "dev_200"].find((k) => keys.includes(k)) ?? keys[0];
}

export function systemsIn(split: Record<string, SystemMetrics>): string[] {
  const known = SYSTEMS.filter((s) => split[s]);
  const extra = Object.keys(split).filter((s) => !(SYSTEMS as readonly string[]).includes(s));
  return [...known, ...extra];
}
