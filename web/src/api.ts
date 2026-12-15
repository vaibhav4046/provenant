import type {
  Activity,
  BulkResult,
  DecisionPage,
  DecisionQuery,
  Tenant,
  UnifiedMemory,
  AuditVerify,
  CommitResult,
  CompareTokens,
  EvidenceResult,
  Health,
  MemoryState,
  Metrics,
  Mode,
  Policies,
  PolicyPack,
  PolicySimulateResult,
  Preset,
  SourcesStatus,
  Ticket,
  TriageResult,
  Usage,
  VoiceProfiles,
} from "./types";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

// FastAPI sends `detail` as a string (our handlers) or a list of {loc, msg} (pydantic validation).
function detailText(detail: unknown): string | null {
  if (typeof detail === "string") return detail;
  if (Array.isArray(detail)) {
    return detail
      .map((d: { loc?: unknown[]; msg?: string }) => `${d.loc?.slice(-1)[0] ?? "input"}: ${d.msg ?? "invalid"}`)
      .join("; ");
  }
  return detail ? JSON.stringify(detail) : null;
}

const OFFLINE = "Backend offline. Start the Provenant API on port 8000, then retry.";

async function call<T>(path: string, body?: unknown): Promise<T> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`, {
      method: body === undefined ? "GET" : "POST",
      headers: body === undefined ? undefined : { "Content-Type": "application/json" },
      body: body === undefined ? undefined : JSON.stringify(body),
    });
  } catch {
    throw new ApiError(0, OFFLINE);
  }
  if (!res.ok) {
    let msg = `${res.status} ${res.statusText}`;
    let parsed = false;
    try {
      msg = detailText((await res.json())?.detail) ?? msg;
      parsed = true;
    } catch {
      /* non-JSON error body: keep the status line */
    }
    // A 5xx without a JSON body comes from the dev proxy, not FastAPI: the API is not running.
    if (!parsed && res.status >= 500) msg = OFFLINE;
    throw new ApiError(res.status, msg);
  }
  return (await res.json()) as T;
}

async function callText(path: string): Promise<string> {
  let res: Response;
  try {
    res = await fetch(`/api${path}`);
  } catch {
    throw new ApiError(0, OFFLINE);
  }
  if (!res.ok) throw new ApiError(res.status, res.status >= 500 ? OFFLINE : `${res.status} ${res.statusText}`);
  return res.text();
}

export const api = {
  health: () => call<Health>("/health"),
  metrics: () => call<Metrics>("/metrics"),
  sources: () => call<SourcesStatus>("/sources/status"),
  usage: () => call<Usage>("/usage"),
  audit: () => call<AuditVerify>("/audit/verify"),
  /** Raw NDJSON audit chain (empty string when nothing has been logged yet). */
  auditExport: () => callText("/audit/export"),
  presets: () => call<Preset[]>("/presets"),
  voices: () => call<VoiceProfiles>("/voice-profiles"),
  evidence: (query: string, mode: Mode, voice_profile: string) =>
    call<EvidenceResult>("/evidence", { query, mode, max_hops: 3, voice_profile }),
  commit: (bundle_id: string, draft_answer: string) => call<CommitResult>("/commit", { bundle_id, draft_answer }),
  compareTokens: (query: string) => call<CompareTokens>("/compare-tokens", { query }),
  memory: () => call<MemoryState>("/memory"),
  memorySync: (source_type: string, target: string) =>
    call<{ job_id: string; status: string }>("/memory/sync", { source_type, target }),
  /** Old servers answer {tickets}, new ones {items,total}: normalised to {tickets,total?}. */
  decisions: (status: "PENDING" | "ALL") =>
    call<{ tickets?: Ticket[]; items?: Ticket[]; total?: number }>(`/decisions?status=${status}`).then((d) => ({
      tickets: d.tickets ?? d.items ?? [],
      total: d.total,
    })),
  /** Filtered page. A server without filtering returns the legacy {tickets} list; the caller filters it. */
  decisionPage: (q: DecisionQuery) => {
    const params = new URLSearchParams();
    for (const [k, v] of Object.entries(q)) if (v !== undefined && v !== "") params.set(k, String(v));
    return call<DecisionPage | { tickets: Ticket[] }>(`/decisions?${params}`);
  },
  bulkDecide: (body: { ids: string[]; disposition: string; reviewer_id: string; rationale: string; human_confirmed: true }) =>
    call<BulkResult>("/decisions/bulk", body),
  memoryUnified: (tenant?: string) =>
    call<UnifiedMemory>(`/memory/unified${tenant ? `?tenant=${encodeURIComponent(tenant)}` : ""}`),
  tenants: () => call<{ tenants: Tenant[] }>("/tenants"),
  dispose: (id: string, body: { disposition: string; reviewer_id: string; rationale: string; human_confirmed: boolean }) =>
    call<{ ticket_id: string; status: string; audit_record_hash: string }>(
      `/decisions/${encodeURIComponent(id)}/disposition`,
      body,
    ),
  triage: (subject: string, alert_context: string, mode: Mode) =>
    call<TriageResult>("/triage", { subject, alert_context, mode }),
  policies: () => call<Policies>("/policies"),
  togglePack: (pack_id: string, enabled: boolean) =>
    call<{ pack_id: string; enabled: boolean; packs: PolicyPack[]; policy_epoch: number }>("/policies/packs/toggle", {
      pack_id,
      enabled,
    }),
  createRule: (body: {
    rule_id: string;
    title: string;
    severity: string;
    framework: string;
    citation: string;
    keywords: string[];
    draft_keywords: string[];
    relations: string[];
    regex: string;
  }) => call<{ file: string; rules: Policies["custom"]; changed: boolean; policy_epoch: number }>("/policies/rule", body),
  deleteCustomPolicy: (filename: string) =>
    fetch(`/api/policies/custom/${encodeURIComponent(filename)}`, { method: "DELETE" }).then(async (res) => {
      if (!res.ok) throw new ApiError(res.status, `${res.status} ${res.statusText}`);
      return (await res.json()) as { deleted: string; policy_epoch: number };
    }),
  simulatePolicies: (body: { question?: string; evidence_text: string; draft?: string; relations?: string[]; mode?: Mode }) =>
    call<PolicySimulateResult>("/policies/simulate", body),
  activity: () => call<Activity>("/activity"),
  runSchedule: (id: string) => call<{ started: boolean }>(`/schedules/${encodeURIComponent(id)}/run`, {}),
  setScheduleEnabled: (id: string, enabled: boolean) =>
    call<{ enabled: boolean }>(`/schedules/${encodeURIComponent(id)}/enabled`, { enabled }),
  uploadPolicy: (filename: string, content: string) =>
    call<{ file: string; rules: Policies["builtin"]; changed: boolean; policy_epoch: number }>("/policies", {
      filename,
      content,
    }),
};
