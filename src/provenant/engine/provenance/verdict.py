"""Typed evidence proof trees, RuleVerdict, and AssessmentBundle models."""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field

from ..epistemic.belnap import BelnapState
from ..policy.schema import PolicyAction, Severity


class ProofEdge(BaseModel):
    """Directed graph edge included in an ownership, contagion, or contract proof path."""

    src: str
    rel: str
    dst: str
    pct: float | None = None
    effective_date: str | None = None
    authority_rank: int = 1
    doc_id: str = ""
    quote_span: str = ""


class EvidenceNode(BaseModel):
    """Exact cited document span backing a rule verdict."""

    doc_id: str
    source_name: str
    effective_date: str | None = None
    authority_rank: int = 1
    quote_span: str = ""
    char_start: int = 0
    char_end: int = 0
    span_verified: bool = True
    graph_path_edges: list[dict[str, Any]] = Field(default_factory=list)


class ProofTree(BaseModel):
    """Complete provenance tree for a single evaluated rule."""

    predicates: dict[str, str] = Field(default_factory=dict)
    evidence: list[EvidenceNode] = Field(default_factory=list)
    graph_paths: list[list[ProofEdge]] = Field(default_factory=list)
    partial_traversal: bool = False
    partial_reasons: list[str] = Field(default_factory=list)
    upstream_unavailable: list[str] = Field(default_factory=list)
    reversals: list[dict[str, Any]] = Field(default_factory=list)


class RuleVerdict(BaseModel):
    """Deterministic verdict emitted for each compiled policy rule."""

    rule_id: str
    domain: str
    title: str
    severity: Severity
    belnap_state: BelnapState
    triggered: bool
    action: PolicyAction
    reason: str
    matched_frameworks: list[str] = Field(default_factory=list)
    zen_trace: dict[str, Any] = Field(default_factory=dict)
    proof_tree: ProofTree = Field(default_factory=ProofTree)
    remediation_playbook: list[str] = Field(default_factory=list)


class AssessmentBundle(BaseModel):
    """Full entity assessment bundle ready for atomic SHA-256 ledger commit."""

    bundle_id: str
    target_id: str
    target_name: str = ""
    evaluated_at: str
    policy_pack_id: str
    policy_pack_version: str
    policy_pack_sha256: str
    preset: str | None = None
    context: dict[str, Any] = Field(default_factory=dict)
    gate: PolicyAction
    triggered_rules: list[str] = Field(default_factory=list)
    hard_lock_rules: list[str] = Field(default_factory=list)
    escalated_rules: list[str] = Field(default_factory=list)
    unknown_rules: list[str] = Field(default_factory=list)
    contradicted_rules: list[str] = Field(default_factory=list)
    verdicts: list[RuleVerdict] = Field(default_factory=list)
    derived: dict[str, Any] = Field(default_factory=dict)
    epistemic_summary: dict[str, Any] = Field(default_factory=dict)
    eval_latency_ms: float = 0.0
    partial_traversal: bool = False
    critical_false_clears: int = 0
