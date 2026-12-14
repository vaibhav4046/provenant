# Provenant build contract (from the team's upgrade, security, enterprise-MCP and A2A addenda)

Provenant is a graph-backed risk and diligence harness on HydraDB and SelfGraph. Enterprises plug it into the AI
assistants they already pay for (Claude, ChatGPT, Copilot) over MCP, or use the Decision Workbench. Positioning:
**Maker-Checker automation under the Three Lines of Defense** — AI does L1 triage and L2 investigation, one human
Decision Lead signs off on material escalations. "95% autonomous triage, 100% auditable sign-off."

## Order of work (gates)

| Milestone | Scope | Gate |
|---|---|---|
| A | `make eval` on MultiHop-RAG: Provenant vs fair vector RAG and reranked RAG; same corpus, model, temperature 0, scorer | real `results/metrics.json` + `results/report.md`, no gold leakage, no invented numbers |
| B | Governance engine, 1-click policy ingestion, Decision Inbox API, hash-chained audit trail | `tests/test_governance.py` (turbo clears verified LOW; turbo cannot bypass HIGH/CRITICAL, broken citations or unanswerable graphs; idempotent policy re-ingest; tamper detection) |
| C | `provenant-mcp` tools on live HydraDB + governance; `docs/MCP_CONFIG.json` | automated MCP client test, exit 0 |
| D | Workbench: landing with MCP connect first; Analyst & Proof, Decision Inbox, Policies & MCP tabs; GTM/README/article from real metrics | zero console errors |
| E | Clean-room: pytest, ruff, probe, eval-smoke; exact Claude connect steps for the demo | printed real numbers |

## Out of scope for this deadline

Voice calling; live AWS S3 / Azure Blob / Slack / Notion OAuth (typed `NotImplementedError` adapters + roadmap in
GTM.md only; never fake connect buttons); multi-tier RBAC / SSO; a custom multi-agent framework.

## Governance engine (deterministic, never reads risk from LLM prose)

- `GovernanceDecision`: `mode` standard|turbo, `risk_tier` LOW|MEDIUM|HIGH|CRITICAL,
  `action` AUTO_CLEARED|HUMAN_APPROVAL_REQUIRED|ABSTAINED_INSUFFICIENT_EVIDENCE, `triggered_rules`, `escalation_reasons`.
- Inputs: HydraDB subgraph entity and relation types (POL-001..004), superseded edges (POL-005), SelfGraph
  `check_answerable` and `check_citations` (POL-006). Rules in `policies/default_corporate_risk_policy.md`.
- `AUTO_CLEARED` only when turbo AND answerable AND citations ok AND no rule triggered AND tier LOW.
- Fail closed: any engine error -> CRITICAL + HUMAN_APPROVAL_REQUIRED.
- POL-006 cannot be overridden by an uploaded policy.

## Audit trail

`artifacts/decision_audit.jsonl`, one canonical JSON line per event: `seq`, `timestamp_utc`, `event_type`, `actor`,
`payload_sha256`, `prev_hash` ("GENESIS" first), `record_hash` = sha256 of the record without it. File-locked
appends. `verify_audit_chain()` -> `make verify-audit`, `GET /api/audit/verify`, `GET /api/audit/export`,
MCP `provenant_verify_audit_trail`.

## MCP tools (read-only unless marked)

L1 `provenant_triage_alert` (0 LLM tokens when unanswerable or clean) · L2 `provenant_investigate_entity`
(max_hops clamped 1..3, temporal transitions, token telemetry) · `provenant_verify_claim` · `provenant_compare_vs_rag`
(prompt-token comparison) · L3 `provenant_list_decision_queue` · MUTATION `provenant_record_disposition`
(CLOSE_FALSE_POSITIVE | ENHANCED_MONITORING | ESCALATE_REGULATORY_LEGAL | REJECT_OR_EXIT; rejects
`human_confirmed != True`, AI reviewer ids, rationale < 10 chars) · MUTATION `provenant_ingest_policy`
· `provenant_verify_audit_trail` · A2A `provenant_a2a_handoff` + `provenant_verify_handoff` (signed envelope).
Existing tools stay: `gather_evidence`, `investigate`, `verify_citations`.

## Security guardrails (each proven by `tests/test_security_guardrails.py`, `make test-security`)

Parameterized Cypher only (static scan) · injection payloads leave node count unchanged · poisoned passage cannot
bypass governance · turbo never clears a triggered rule · fail closed · fabricated `[99]` quarantined · MCP
self-approval blocked · POL-006 not disableable · audit tamper detected with line number · payload caps
(query 2000 chars, policy 100 KB, `.md/.txt/.json` only -> 415), secret redaction in errors, budget cap.
Evidence fenced as `<untrusted_evidence id="n">` in the generator prompt; never `dangerouslySetInnerHTML`.

## Cascade and voice (after B and C pass)

Stage 0 graph + checks (0 tokens) -> Stage 1 Maker (compact packet) -> Stage 2 Challenger only on MEDIUM+ or
superseded edges, objections must cite `[n]`/edge/policy, max 1 revision -> Stage 3 deterministic arbiter.
Executive voice profiles (`cro_direct`, `board_memo`, `ops_rapid`) applied before `check_citations`.

## Local / air-gapped

OpenAI-compatible endpoint via `LLM_API_BASE` (Ollama / vLLM); compact synthesis context for 7–8B models; report
measured prompt tokens Provenant vs vector RAG; never claim a local-model benchmark that was not run.
