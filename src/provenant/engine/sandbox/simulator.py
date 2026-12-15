"""Strict read-only counterfactual simulator over DeltaOverlayGraphRepository."""

from __future__ import annotations

import time
from typing import Any

from pydantic import BaseModel, Field

from ..epistemic.belnap import FactClaim
from ..epistemic.closure import evaluate_entity
from ..policy.compiler import CompiledPolicyPack, PolicyCompilationError, validate_policy_pack
from ..policy.schema import PolicyAction, PolicyPack
from ..ports.interfaces import DeltaOverlayGraphRepository, GraphEdge, GraphEntity, GraphRepository
from ..provenance.audit_ledger import AtomicAuditLedger


class SimulationRequest(BaseModel):
    """Counterfactual delta inputs evaluated strictly in memory without mutating canonical state."""

    target_id: str
    baseline_preset: str | None = None
    preset: str | None = None
    context_overrides: dict[str, Any] = Field(default_factory=dict)
    entities_patch: list[dict[str, Any]] = Field(default_factory=list)
    edges_add: list[dict[str, Any]] = Field(default_factory=list)
    claims_add: list[dict[str, Any]] = Field(default_factory=list)
    facts_override: dict[str, Any] = Field(default_factory=dict)
    epistemic_override: dict[str, str] = Field(default_factory=dict)
    rule_overrides: dict[str, dict[str, Any]] = Field(default_factory=dict)
    upstream_unavailable: list[str] = Field(default_factory=list)


class RuleDiff(BaseModel):
    """Per-rule change between baseline and simulated counterfactual state."""

    rule_id: str
    before_action: PolicyAction
    after_action: PolicyAction
    before_belnap: str
    after_belnap: str


class SimulationDiff(BaseModel):
    """Structured counterfactual diff emitted by POST /api/v1/simulate."""

    target_id: str
    baseline_gate: PolicyAction
    simulated_gate: PolicyAction
    newly_triggered: list[str]
    resolved: list[str]
    gate_changes: list[RuleDiff]
    baseline_bundle_id: str
    simulated_bundle_id: str
    canonical_epoch_before: int
    canonical_epoch_after: int
    ledger_records_before: int | None = None
    ledger_records_after: int | None = None
    latency_ms: float


class CounterfactualSandbox:
    """Runs counterfactual what-if assessments on DeltaOverlayGraphRepository without side effects."""

    def __init__(
        self,
        compiled: CompiledPolicyPack,
        repo: GraphRepository,
        ledger: AtomicAuditLedger | None = None,
    ) -> None:
        self.compiled = compiled
        self.repo = repo
        self.ledger = ledger

    def _compile_with_rule_overrides(self, overrides: dict[str, dict[str, Any]]) -> CompiledPolicyPack:
        if not overrides:
            return self.compiled
        pack_dict = self.compiled.pack.model_dump(mode="python")
        by_id = {r["id"]: r for r in pack_dict["rules"]}
        for rid, patch in overrides.items():
            if rid not in by_id:
                raise PolicyCompilationError([f"Unknown rule_id in rule_overrides: '{rid}'"])
            for k, v in patch.items():
                if k in {
                    "condition", "action", "severity", "unknown_behavior",
                    "contradiction_behavior", "freshness_sla_days",
                }:
                    by_id[rid][k] = v
        new_pack = PolicyPack.model_validate(pack_dict)
        errors = validate_policy_pack(new_pack)
        if errors:
            raise PolicyCompilationError(errors)
        return CompiledPolicyPack(new_pack, f"sandbox:{self.compiled.sha256[:16]}")

    def simulate(self, req: SimulationRequest) -> SimulationDiff:
        t0 = time.perf_counter()
        epoch_before = self.repo.epoch
        ledger_before = self.ledger.verify_chain()["records"] if self.ledger is not None else None

        baseline = evaluate_entity(
            self.compiled,
            req.target_id,
            self.repo,
            preset=req.baseline_preset,
        )

        # Construct isolated read-only overlay; canonical repository is never mutated.
        ro_base = DeltaOverlayGraphRepository(self.repo)
        overlay = DeltaOverlayGraphRepository(
            ro_base,
            entities_patch=[GraphEntity.model_validate(e) for e in req.entities_patch],
            edges_add=[GraphEdge.model_validate(e) for e in req.edges_add],
            claims_add=[FactClaim.model_validate(c) for c in req.claims_add],
        )
        sim_compiled = self._compile_with_rule_overrides(req.rule_overrides)

        simulated = evaluate_entity(
            sim_compiled,
            req.target_id,
            overlay,
            facts_override=req.facts_override or None,
            epistemic_override=req.epistemic_override or None,
            upstream_unavailable=set(req.upstream_unavailable) if req.upstream_unavailable else None,
            preset=req.preset if req.preset is not None else req.baseline_preset,
            context_overrides=req.context_overrides or None,
        )

        epoch_after = self.repo.epoch
        ledger_after = self.ledger.verify_chain()["records"] if self.ledger is not None else None
        if epoch_before != epoch_after:
            raise RuntimeError("Sandbox isolation invariant violated: canonical repo mutated")
        if ledger_before != ledger_after:
            raise RuntimeError("Sandbox isolation invariant violated: canonical audit ledger mutated")

        before_trig = set(baseline.triggered_rules)
        after_trig = set(simulated.triggered_rules)
        newly_triggered = sorted(after_trig - before_trig)
        resolved = sorted(before_trig - after_trig)

        b_map = {v.rule_id: v for v in baseline.verdicts}
        s_map = {v.rule_id: v for v in simulated.verdicts}
        diffs: list[RuleDiff] = []
        for rid, bv in b_map.items():
            sv = s_map.get(rid)
            if sv is None:
                continue
            if bv.action != sv.action or bv.belnap_state != sv.belnap_state:
                diffs.append(
                    RuleDiff(
                        rule_id=rid,
                        before_action=bv.action,
                        after_action=sv.action,
                        before_belnap=bv.belnap_state.value,
                        after_belnap=sv.belnap_state.value,
                    )
                )

        return SimulationDiff(
            target_id=req.target_id,
            baseline_gate=baseline.gate,
            simulated_gate=simulated.gate,
            newly_triggered=newly_triggered,
            resolved=resolved,
            gate_changes=diffs,
            baseline_bundle_id=baseline.bundle_id,
            simulated_bundle_id=simulated.bundle_id,
            canonical_epoch_before=epoch_before,
            canonical_epoch_after=epoch_after,
            ledger_records_before=ledger_before,
            ledger_records_after=ledger_after,
            latency_ms=round((time.perf_counter() - t0) * 1000.0, 3),
        )
