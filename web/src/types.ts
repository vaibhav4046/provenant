// Mirrors the JSON returned by provenant/api/server.py. Fields the backend may omit are optional.

export type Mode = "turbo" | "standard";

export interface Health {
  hydradb_ready: boolean;
  namespace?: string;
  graph_counts?: { entities: number; relations: number; sources: number } | null;
  systems?: string[];
  errors?: Record<string, string>;
  model?: string;
  metrics_available?: boolean;
}

export interface SourcesStatus {
  hydradb_corpus?: { status: string; counts?: Health["graph_counts"] };
  policy_pack?: { status: string; builtin?: string[]; custom?: string[] };
  obsidian?: { status: string; notes?: number };
  github?: { status: string; docs?: number };
  llm_api_key_required?: boolean;
}

export interface SystemMetrics {
  n?: number;
  official?: number;
  em?: number;
  f1?: number;
  by_type?: Record<string, { official?: number; n?: number }>;
  abstention?: { f1?: number; precision?: number; recall?: number };
  retrieval?: Record<string, number | undefined>;
  citations?: { integrity_rate?: number; strict_support_rate?: number };
  latency_ms?: { p50?: number; p95?: number };
  tokens?: { prompt_mean?: number };
  cost?: { usd_per_query?: number; prompt_tokens_per_query?: number };
}

export interface Metrics {
  status?: string;
  detail?: string;
  splits?: Record<string, Record<string, SystemMetrics>>;
  meta?: { git_commit?: string; generated_at?: string; contract?: { model?: string } };
}

export interface Usage {
  total_calls: number;
  zero_llm_token_calls: number;
  by_status: Record<string, number>;
  cache_hits: number;
  cache_hit_rate_pct: number;
  warm_p50_ms: number | null;
  cold_p50_ms: number | null;
  prompt_tokens_saved_vs_rag: number;
  corpus_epoch: number;
  policy_epoch: number;
}

export interface AuditVerify {
  ok: boolean;
  records: number;
  head?: string;
  broken_line?: number;
  reason?: string;
}

export interface Preset {
  qid: string;
  question_type: string;
  query: string;
  reference_answer: string;
}

export interface EvidenceRecord {
  n: number;
  kind: string;
  id: string;
  text: string;
  url?: string;
  source?: string;
  published_at?: string;
}

export interface GraphNode {
  id: string;
  name: string;
  type: string;
}

export interface GraphEdge {
  src: string;
  rel: string;
  dst: string;
  current: boolean;
  event_time?: string | null;
  id: string;
}

export interface GovernanceFlags {
  mode?: string;
  risk_tier: string;
  action: string;
  triggered_rules: string[];
  escalation_reasons: string[];
}

export interface EvidenceResult {
  status: "READY_FOR_HOST_SYNTHESIS" | "ABSTAINED_INSUFFICIENT_EVIDENCE";
  bundle_id: string;
  compact_evidence_packet?: string | null;
  records?: EvidenceRecord[];
  hydra_graph_path?: { seeds: string[]; hubs?: string[]; nodes: GraphNode[]; edges: GraphEdge[] };
  temporal_alerts?: string[];
  pre_governance_flags: GovernanceFlags;
  provenant_packet_tokens?: number;
  estimated_rag_tokens?: number | null;
  token_reduction_pct?: number | null;
  latency_ms?: number;
  cache?: "hit" | "miss";
  reason?: unknown;
}

export interface CommitResult {
  bundle_id: string;
  decision: GovernanceFlags;
  citations: { ok?: boolean; unknown?: number[]; cited?: number[]; issues?: string };
  ticket_id?: string;
  execution_directive: string;
  audit_record_hash: string;
  handoff?: Record<string, unknown> & { signature?: string };
}

export interface CompareTokens {
  provenant: {
    status: string;
    packet_tokens: number;
    records: number;
    graph_edges: number;
    superseded_edges: number;
    rules: string[];
  };
  vector_rag:
    | { context_tokens: number; chunks: number; graph_edges: number; superseded_edges: number; top_sources: string[] }
    | { available: false; reason?: string };
}

export type VoiceProfiles = Record<string, { name: string; rules: string[] }>;

export interface MemoryJob {
  id: string;
  kind: string;
  target: string;
  status: string;
  detail?: string;
}

export interface MemoryState {
  namespaces: {
    corpus?: Health["graph_counts"];
    policies?: number;
    memory?: { notes: number; by_source: Record<string, number> };
    tickets?: number;
  };
  jobs: MemoryJob[];
  epochs?: Record<string, number>;
}

export interface Ticket {
  id: string;
  /** Unix seconds. */
  created?: number;
  status: string;
  risk_tier: string;
  rules: string[];
  summary: string;
  data?: {
    question?: string;
    draft?: string;
    decision?: GovernanceFlags;
    records?: EvidenceRecord[];
    edges?: GraphEdge[];
  };
  disposition?: string | null;
  reviewer?: string | null;
  rationale?: string | null;
}

export interface TriageResult {
  status: string;
  verdict: string;
  ticket_id?: string | null;
  risk_tier: string;
  triggered_rules: string[];
}

export interface PolicyRule {
  rule_id: string;
  title: string;
  severity: string;
  pack?: string;
  framework?: string;
  citation?: string;
  checks?: string;
  url?: string;
  keywords?: string[];
  draft_keywords?: string[];
  relations?: string[];
  regex?: string;
}

export interface PolicyPack {
  id: string;
  title: string;
  framework: string;
  citation: string;
  enabled: boolean;
  default_on: boolean;
  can_disable: boolean;
  rules: PolicyRule[];
}

export interface Policies {
  builtin: PolicyRule[];
  packs?: PolicyPack[];
  custom: PolicyRule[];
  files: string[];
  total_builtin?: number;
  total_custom?: number;
  policy_epoch?: number;
}

export interface PolicySimulateResult {
  decision: GovernanceFlags & {
    mode: string;
    risk_tier: string;
    action: string;
    rule_citations?: { rule_id: string; framework: string; citation: string }[];
  };
  execution_directive: string;
  llm_tokens_used: number;
}

// GET /api/activity: everything that runs (live jobs, schedules, recent events).
export interface ActivityHealth {
  graph_online: boolean;
  audit_ok: boolean;
  waiting_signoffs: number;
  oldest_wait_hours: number | null;
}
export interface RunningJob {
  id: string;
  kind: string;
  label: string;
  started: string;
  detail: string;
}
export interface ScheduledJob {
  id: string;
  name: string;
  what: string;
  schedule: string;
  enabled: boolean;
  last_run: string | null;
  last_status: "ok" | "failed" | "running" | "never" | (string & {});
  last_output: string;
  next_run: string | null;
  can_run_now: boolean;
}
export interface ActivityEvent {
  ts: string;
  what: string;
  result: string;
  ms: number;
}
export interface Activity {
  health: ActivityHealth;
  running: RunningJob[];
  scheduled: ScheduledJob[];
  recent: ActivityEvent[];
}

// Decision queue (GET /api/decisions with filters) and bulk decisions (POST /api/decisions/bulk).
export type Disposition =
  | "APPROVE_RELEASE"
  | "CLOSE_FALSE_POSITIVE"
  | "ENHANCED_MONITORING"
  | "ESCALATE_REGULATORY_LEGAL"
  | "REJECT_OR_EXIT";
export interface DecisionQuery {
  status?: "PENDING" | "ALL";
  risk?: string;
  rule?: string;
  q?: string;
  limit?: number;
  offset?: number;
}
export interface DecisionPage {
  items: Ticket[];
  total: number;
  counts?: { by_risk?: Record<string, number>; by_rule?: Record<string, number> };
}
export interface BulkResult {
  done: number;
  failed: { id: string; error: string }[];
}

// Unified memory (GET /api/memory/unified) and tenants (GET /api/tenants).
export interface UnifiedNote {
  title: string;
  source: "vault" | "graph" | (string & {});
  tenant: string;
  path: string;
  updated: string;
  chars: number;
}
export interface UnifiedMemory {
  notes: UnifiedNote[];
  sync: { last_pass: string | null; needs_attention: boolean; detail: string };
}
export interface Tenant {
  id: string;
  notes: number;
  waiting: number;
}
