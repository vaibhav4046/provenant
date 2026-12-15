"""Strict Pydantic v2 PolicyPack schema and typed variable registry."""

from __future__ import annotations

import math
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator, model_validator

Severity = Literal["LOW", "MEDIUM", "HIGH", "CRITICAL"]
PolicyAction = Literal["AUTO_CLEAR", "FLAG_MONITOR", "SOFT_ESCALATE", "HARD_LOCK"]
VarType = Literal["number", "bool", "string", "belnap"]

SEVERITY_RANK: dict[str, int] = {"LOW": 0, "MEDIUM": 1, "HIGH": 2, "CRITICAL": 3}
ACTION_RANK: dict[str, int] = {"AUTO_CLEAR": 0, "FLAG_MONITOR": 1, "SOFT_ESCALATE": 2, "HARD_LOCK": 3}

# Typed variable registry checked statically by the compiler before runtime.
VARIABLE_TYPES: dict[str, VarType] = {
    # ctx.*
    "ctx.deal_value_usd": "number",
    "ctx.entity_revenue_usd": "number",
    "ctx.entity_equity_usd": "number",
    "ctx.materiality_pct": "number",
    "ctx.litigation_abs_floor_usd": "number",
    "ctx.rpt_materiality_pct": "number",
    "ctx.rpt_abs_floor_usd": "number",
    "ctx.min_runway_months": "number",
    "ctx.max_customer_concentration_pct": "number",
    "ctx.max_coc_arr_exposure_pct": "number",
    "ctx.max_shell_hop_depth": "number",
    "ctx.max_c_suite_exits_12m": "number",
    "ctx.jurisdiction_tier": "string",
    "ctx.handles_pii_or_prod": "bool",
    "ctx.is_financial_entity_dora": "bool",
    "ctx.default_freshness_days": "number",
    # derived.*
    "derived.direct_sanctions_hit": "bool",
    "derived.aggregated_sanctioned_ownership_pct": "number",
    "derived.sanctioned_control_flag": "bool",
    "derived.ownership_hop_depth": "number",
    "derived.secrecy_jurisdiction_in_chain": "bool",
    "derived.unidentified_ubo_pct": "number",
    "derived.pep_ownership_pct": "number",
    "derived.pep_board_control": "bool",
    "derived.soe_ownership_pct": "number",
    "derived.officer_active_company_count": "number",
    "derived.shared_sanctioned_address_cluster": "bool",
    "derived.ownership_transfer_pct_90d": "number",
    "derived.prior_owner_high_risk": "bool",
    "derived.spv_newly_incorporated_days": "number",
    "derived.c_suite_exits_12m": "number",
    "derived.cfo_or_gc_exit_6m": "number",
    "derived.disqualified_director_present": "bool",
    "derived.director_prior_insolvencies_5y": "number",
    "derived.coc_terminable_arr_pct": "number",
    "derived.coc_critical_supplier_trigger": "bool",
    "derived.fourth_party_spof_detected": "bool",
    "derived.unapproved_high_risk_subprocessor": "bool",
    "derived.single_source_restricted_geo_pct": "number",
    "derived.uflpa_entity_list_path_found": "bool",
    "derived.sanctioned_vessel_or_flag_hop_hit": "bool",
    "derived.contradicted_fact_count": "number",
    "derived.temporal_polarity_reversal_count": "number",
    "derived.stale_critical_or_high_fact_count": "number",
    "derived.unanchored_claim_count": "number",
    "derived.unknown_critical_predicate_count": "number",
    "derived.graph_coverage_ratio": "number",
    # facts.*
    "facts.audit_opinion": "string",
    "facts.debt_maturity_wall_12m_usd": "number",
    "facts.unrestricted_cash_usd": "number",
    "facts.off_balance_sheet_liability_usd": "number",
    "facts.net_monthly_burn_usd": "number",
    "facts.top_customer_revenue_pct": "number",
    "facts.top_3_customers_revenue_pct": "number",
    "facts.active_litigation_claim_usd": "number",
    "facts.unresolved_tax_liens_usd": "number",
    "facts.related_party_tx_usd": "number",
    "facts.rpt_arms_length_verified": "bool",
    "facts.rpt_disclosed": "bool",
    "facts.independent_audit_committee": "bool",
    "facts.single_signatory_treasury": "bool",
    "facts.single_key_person_revenue_or_tech_pct": "number",
    "facts.retention_agreement_signed": "bool",
    "facts.contract_liability_cap_type": "string",
    "facts.dora_exit_transition_clause": "bool",
    "facts.forensic_remediation_verified": "bool",
    "facts.has_valid_soc2_or_iso27001": "bool",
    "facts.security_cert_expired_days": "number",
    "facts.soc2_unqualified_opinion": "bool",
    "facts.exposed_cisa_kev_count": "number",
    "facts.bcp_drp_last_tested_days": "number",
    "facts.rto_exceeds_sla": "bool",
    # epistemic.*
    "epistemic.going_concern_flag": "belnap",
    "epistemic.debt_covenant_breach": "belnap",
    "epistemic.debt_waiver_required": "belnap",
    "epistemic.auditor_resignation_24m": "belnap",
    "epistemic.financial_restatement_24m": "belnap",
    "epistemic.material_weakness_icfr": "belnap",
    "epistemic.class_action_pending": "belnap",
    "epistemic.active_regulatory_enforcement": "belnap",
    "epistemic.government_debarment": "belnap",
    "epistemic.license_revocation_threat": "belnap",
    "epistemic.core_ip_litigation": "belnap",
    "epistemic.missing_founder_ip_assignment": "belnap",
    "epistemic.copyleft_viral_contamination": "belnap",
    "epistemic.fcpa_ukba_investigation": "belnap",
    "epistemic.substantiated_whistleblower_alert": "belnap",
    "epistemic.payroll_tax_arrears": "belnap",
    "epistemic.unannounced_ma_or_spinoff_signal": "belnap",
    "epistemic.pe_lbo_leverage_event": "belnap",
    "epistemic.broad_non_compete_clause": "belnap",
    "epistemic.mfn_pricing_clause": "belnap",
    "epistemic.territorial_exclusivity_lock": "belnap",
    "epistemic.anti_assignment_blocks_merger": "belnap",
    "epistemic.material_breach_18m": "belnap",
    "epistemic.active_prod_credential_leak": "belnap",
    "epistemic.export_control_dual_use_violation": "belnap",
    "epistemic.forced_labor_customs_detention": "belnap",
    "epistemic.environmental_enforcement_active": "belnap",
    "epistemic.esg_claim_contradicts_filing": "belnap",
    "epistemic.ais_dark_voyage_evasion": "belnap",
}


def _assert_finite_dict(d: dict[str, Any], where: str) -> dict[str, Any]:
    for k, v in d.items():
        if isinstance(v, float) and not math.isfinite(v):
            raise ValueError(f"{where}.{k} must be finite, got {v}")
    return d


class PolicyPackMeta(BaseModel):
    id: str
    name: str
    version: str
    schema_version: str = "1.0"
    rule_count: int | None = None
    epistemic_model: str = "BELNAP_4_VALUED"
    frameworks: list[str] = Field(default_factory=list)


class InvariantsSpec(BaseModel):
    forbid_auto_clear_on_unknown_severities: list[Severity] = Field(default_factory=lambda: ["CRITICAL", "HIGH"])
    forbid_auto_clear_on_contradicted: bool = True
    require_evidence_span_for_all_verdicts: bool = True
    hash_chain_audit_required: bool = True
    max_turbo_auto_clear_severity: Severity = "LOW"


class RequiredEvidenceSpec(BaseModel):
    min_sources: int = Field(0, ge=0)
    min_authority_rank: int = Field(1, ge=1, le=10)
    preferred_sources: list[str] = Field(default_factory=list)


class RuleSpec(BaseModel):
    id: str
    domain: str
    title: str
    severity: Severity
    action: PolicyAction
    frameworks: list[str] = Field(default_factory=list)
    graph_query: str | None = None
    condition: str
    unknown_behavior: PolicyAction = "SOFT_ESCALATE"
    contradiction_behavior: PolicyAction = "HARD_LOCK"
    freshness_sla_days: int = Field(180, ge=1)
    required_evidence: RequiredEvidenceSpec = Field(default_factory=RequiredEvidenceSpec)
    remediation_playbook: list[str] = Field(default_factory=list)


class PolicyPack(BaseModel):
    policy_pack: PolicyPackMeta
    invariants: InvariantsSpec = Field(default_factory=InvariantsSpec)
    authority_hierarchy: dict[int, str] = Field(default_factory=dict)
    context_defaults: dict[str, Any] = Field(default_factory=dict)
    presets: dict[str, dict[str, Any]] = Field(default_factory=dict)
    rules: list[RuleSpec] = Field(default_factory=list)

    @field_validator("context_defaults")
    @classmethod
    def _finite_defaults(cls, v: dict[str, Any]) -> dict[str, Any]:
        return _assert_finite_dict(v, "context_defaults")

    @field_validator("presets")
    @classmethod
    def _finite_presets(cls, v: dict[str, dict[str, Any]]) -> dict[str, dict[str, Any]]:
        for pname, pvals in v.items():
            _assert_finite_dict(pvals, f"presets.{pname}")
        return v

    @model_validator(mode="after")
    def _check_counts_and_presets(self) -> PolicyPack:
        if self.policy_pack.rule_count is not None and self.policy_pack.rule_count != len(self.rules):
            raise ValueError(
                f"policy_pack.rule_count ({self.policy_pack.rule_count}) != actual rules ({len(self.rules)})"
            )
        for pname, pvals in self.presets.items():
            unknown = set(pvals) - set(self.context_defaults)
            if unknown:
                raise ValueError(f"preset {pname} sets unknown context keys: {sorted(unknown)}")
        return self
