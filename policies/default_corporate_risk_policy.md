# Provenant Corporate Risk & Diligence Policy Pack

- **Policy Pack ID:** `corp-diligence-v1`
- **Owner:** Office of the Chief Risk Officer & Investment Committee
- **Effective Date:** 2026-01-01
- **Scope:** All automated counterparty diligence, M&A screening, competitive intelligence and executive briefing outputs produced through Provenant (Workbench and MCP).
- **Enforcement Mode:** Deterministic, after retrieval and before release. **Turbo Mode** may auto-clear `LOW` findings only when no rule triggers and every graph and citation check passes.

---

## Rule POL-001: Active Litigation, Antitrust & Regulatory Enforcement

- **Rule ID:** `POL-001`
- **Category:** Legal & Regulatory Risk
- **Severity:** `CRITICAL`
- **Turbo Mode Bypass:** `FORBIDDEN`
- **Default Action:** `HUMAN_APPROVAL_REQUIRED`
- **Entity Types:** `Organization`, `Person`, `Event`
- **Relation Types:** `SUED`, `SUED_BY`, `INVESTIGATED_BY`, `FINED_BY`, `CHARGED_WITH`, `SANCTIONED_BY`, `SETTLED_WITH`
- **Event Subtypes:** `lawsuit`, `litigation`, `antitrust`, `regulatory_action`, `enforcement`, `indictment`, `settlement`
- **Graph Condition:** A traversed edge or retrieved entity on the reasoning path matches legal enforcement, a regulatory investigation or material litigation involving a queried counterparty.
- **Policy Statement:** Agents may compile timelines and summarize filings or news about litigation, antitrust scrutiny or enforcement. They may never clear a counterparty or finalize a risk determination without human legal or risk sign-off.
- **Audit Requirement:** Attach the full multi-hop HydraDB path, the cited sources `[n]` and their publication dates to the ticket.

## Rule POL-002: M&A, Divestitures & Material Ownership Changes

- **Rule ID:** `POL-002`
- **Category:** Counterparty & Control Risk
- **Severity:** `HIGH`
- **Turbo Mode Bypass:** `FORBIDDEN`
- **Default Action:** `HUMAN_APPROVAL_REQUIRED`
- **Entity Types:** `Organization`, `Product`, `Event`
- **Relation Types:** `ACQUIRED`, `ACQUIRED_BY`, `MERGED_WITH`, `DIVESTED`, `INVESTED_IN`, `SUBSIDIARY_OF`, `PARTNERED_WITH`
- **Event Subtypes:** `acquisition`, `merger`, `buyout`, `divestiture`, `spin_off`, `takeover`, `stake_purchase`
- **Graph Condition:** A traversed path establishes a change of control, acquisition, merger, divestiture or strategic ownership link between evaluated organizations.
- **Policy Statement:** Ownership changes create change-of-control liabilities, vendor concentration and conflicts of interest. Findings that involve M&A or restructuring need human diligence review before clearance.
- **Audit Requirement:** Record the parent-subsidiary chain, transaction status (rumored, announced, completed, blocked) and the date of each milestone.

## Rule POL-003: C-Suite, Founder & Board Governance Turnover

- **Rule ID:** `POL-003`
- **Category:** Key-Person & Governance Risk
- **Severity:** `HIGH`
- **Turbo Mode Bypass:** `FORBIDDEN`
- **Default Action:** `HUMAN_APPROVAL_REQUIRED`
- **Entity Types:** `Person`, `Organization`, `Event`
- **Relation Types:** `APPOINTED_AS`, `RESIGNED_FROM`, `FIRED_FROM`, `REPLACED`, `STEPPED_DOWN`, `CEO_OF`, `BOARD_MEMBER_OF`
- **Event Subtypes:** `executive_departure`, `leadership_change`, `board_shakeup`, `appointment`, `ousting`
- **Graph Condition:** A traversed path shows an executive departure, removal, interim appointment or board conflict at a covered organization.
- **Policy Statement:** Leadership instability is a leading indicator of strategic and governance risk. Findings on executive turnover, or on leadership states that conflict over time, go to the Decision Inbox.
- **Audit Requirement:** Show predecessor, successor, effective date, and whether an earlier leadership fact was superseded in HydraDB.

## Rule POL-004: Material Financial, Operational & Security Disruptions

- **Rule ID:** `POL-004`
- **Category:** Financial & Operational Risk
- **Severity:** `HIGH`
- **Turbo Mode Bypass:** `FORBIDDEN`
- **Default Action:** `HUMAN_APPROVAL_REQUIRED`
- **Entity Types:** `Organization`, `Product`, `Metric`, `Event`
- **Relation Types:** `REPORTED_METRIC`, `DISCONTINUED`, `RECALLED`, `SUFFERED_BREACH`, `LAID_OFF`, `FILED_BANKRUPTCY`, `DOWNGRADED_BY`
- **Event Subtypes:** `layoffs`, `bankruptcy`, `insolvency`, `data_breach`, `outage`, `product_recall`, `earnings_miss`, `restructuring`
- **Graph Condition:** A traversed path links an organization or flagship product to insolvency, layoffs, a breach, a recall or a material adverse event.
- **Policy Statement:** Financial and operational shocks affect creditworthiness, supply continuity and portfolio exposure. Turbo Mode stops and escalates any brief that contains them.
- **Audit Requirement:** Keep the exact reported metrics, reporting period and source, with no extrapolation.

## Rule POL-005: Temporal State Reversal & Superseded Fact Disclosure

- **Rule ID:** `POL-005`
- **Category:** Temporal Integrity & Stale-Data Prevention
- **Severity:** `HIGH`
- **Turbo Mode Bypass:** `FORBIDDEN`
- **Default Action:** `HUMAN_APPROVAL_REQUIRED`
- **Entity Types:** `*`
- **Relation Types:** `*`
- **Event Subtypes:** `fact_superseded`, `status_change`, `policy_reversal`
- **Graph Condition:** The reasoning path contains a superseded edge, or HydraDB holds two or more conflicting states for the same (subject, predicate) at different event times.
- **Policy Statement:** Facts true in an earlier window often stop being true. When HydraDB shows an earlier claim was superseded, show both the retired and the current state with dates and lock the decision for human confirmation.
- **Audit Requirement:** Show the transition as `old_state [date_1] -> new_state [date_2]` in the Workbench path view and in the MCP response.

## Rule POL-006: Epistemic Integrity — Unanswerable Graphs & Citation Violations

- **Rule ID:** `POL-006`
- **Category:** Zero-Hallucination & Provenance Compliance
- **Severity:** `CRITICAL`
- **Turbo Mode Bypass:** `FORBIDDEN`
- **Default Action:** `ABSTAINED_INSUFFICIENT_EVIDENCE`
- **Entity Types:** `*`
- **Relation Types:** `*`
- **Event Subtypes:** `missing_entity`, `disconnected_subgraph`, `hub_only_bridge`, `invalid_citation`
- **Graph Condition:** SelfGraph `check_answerable` fails (including hub-only paths), or `check_citations` finds an invalid or unsupported citation.
- **Policy Statement:** No unsupported inference, invented citation or hub-only coincidence may reach an executive brief or be auto-cleared. With no verified path between the query entities, Provenant abstains ("Insufficient information."). If citation checking fails after generation, the release is blocked and escalated as `CRITICAL`.
- **Audit Requirement:** Log the structural reason (`missing_entities`, `disconnected_graph`, `hub_only` or `invalid_citation_ids`) to the hash-chained audit trail.

---

## Resolution Precedence

1. **Block / abstain (POL-006)** first. A failed `check_answerable` returns `ABSTAINED_INSUFFICIENT_EVIDENCE` with no generation cost. A failed `check_citations` blocks release and opens a `CRITICAL` ticket.
2. **Hard lock (POL-001 to POL-005).** Any matching `HIGH` or `CRITICAL` rule sets `HUMAN_APPROVAL_REQUIRED` and opens a pending ticket, in Turbo Mode too.
3. **Turbo auto-clearance (LOW only).** No rule triggered and both checks passed: Turbo sets `AUTO_CLEARED` and appends a hash-chained audit record; Standard returns the verified output as `LOW` for optional one-click sign-off.
