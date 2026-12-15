"""Bounded cycle-safe graph closure, Belnap evaluation, and full 41-rule entity assessment."""

from __future__ import annotations

import time
import uuid
from datetime import UTC, date, datetime
from typing import Any

from pydantic import BaseModel, Field

from ..policy.compiler import CompiledPolicyPack
from ..policy.schema import ACTION_RANK, VARIABLE_TYPES, PolicyAction
from ..ports.interfaces import GraphEdge, GraphEntity, GraphRepository
from ..provenance.verdict import AssessmentBundle, EvidenceNode, ProofEdge, ProofTree, RuleVerdict
from ..telemetry import EngineTelemetry
from .belnap import BelnapState, resolve_temporal_supersession

SECRECY_JURISDICTIONS = frozenset(
    {
        "VG",
        "KY",
        "BVI",
        "PA",
        "SC",
        "MU",
        "BZ",
        "JE",
        "GG",
        "IM",
        "LI",
        "BS",
        "BM",
        "CAYMAN ISLANDS",
        "BRITISH VIRGIN ISLANDS",
        "PANAMA",
        "SEYCHELLES",
    }
)
RESTRICTED_SUPPLY_JURISDICTIONS = frozenset({"CN-XJ", "KP", "IR", "SY", "RU", "BY", "HIGH_RISK_EXPORT"})
CHIEF_ROLES = frozenset({"CEO", "CFO", "COO", "CTO", "CISO", "GC", "GENERAL_COUNSEL", "CCO"})
FINANCE_LEGAL_ROLES = frozenset({"CFO", "GC", "GENERAL_COUNSEL", "CISO"})


class OwnershipClosureResult(BaseModel):
    """Deterministic multi-hop ownership & OFAC/BIS 50% rule closure."""

    direct_sanctions_hit: bool = False
    aggregated_sanctioned_ownership_pct: float = 0.0
    sanctioned_control_flag: bool = False
    ownership_hop_depth: int = 0
    secrecy_jurisdiction_in_chain: bool = False
    unidentified_ubo_pct: float = 0.0
    pep_ownership_pct: float = 0.0
    pep_board_control: bool = False
    soe_ownership_pct: float = 0.0
    ownership_transfer_pct_90d: float = 0.0
    prior_owner_high_risk: bool = False
    spv_newly_incorporated_days: int = 9999
    proof_paths: list[list[dict[str, Any]]] = Field(default_factory=list)
    partial_traversal: bool = False
    partial_reasons: list[str] = Field(default_factory=list)


class ContagionClosureResult(BaseModel):
    """Governance, M&A contract, 4th-party cyber, and supply-chain contagion closure."""

    c_suite_exits_12m: int = 0
    cfo_or_gc_exit_6m: int = 0
    disqualified_director_present: bool = False
    director_prior_insolvencies_5y: int = 0
    officer_active_company_count: int = 0
    shared_sanctioned_address_cluster: bool = False
    coc_terminable_arr_pct: float = 0.0
    coc_critical_supplier_trigger: bool = False
    fourth_party_spof_detected: bool = False
    unapproved_high_risk_subprocessor: bool = False
    single_source_restricted_geo_pct: float = 0.0
    uflpa_entity_list_path_found: bool = False
    sanctioned_vessel_or_flag_hop_hit: bool = False
    proof_edges: list[dict[str, Any]] = Field(default_factory=list)
    partial_traversal: bool = False
    partial_reasons: list[str] = Field(default_factory=list)


def _edge_dict(e: GraphEdge) -> dict[str, Any]:
    return {
        "src": e.src,
        "rel": e.rel,
        "dst": e.dst,
        "pct": e.pct,
        "effective_date": e.effective_date.isoformat() if e.effective_date else None,
        "authority_rank": e.authority_rank,
        "doc_id": e.doc_id,
        "quote_span": e.quote_span,
    }


def _days_since(d: date | None, as_of: date) -> int | None:
    if d is None:
        return None
    return max(0, (as_of - d).days)


def compute_effective_ownership(
    repo: GraphRepository,
    target_id: str,
    *,
    max_hops: int = 5,
    max_visited_nodes: int = 500,
    max_paths: int = 500,
    budget_ms: float = 50.0,
    as_of: date | None = None,
) -> OwnershipClosureResult:
    """Compute cycle-safe, budget-capped ownership dilution and OFAC/BIS 50% blocked inheritance."""
    t0 = time.perf_counter()
    ref_day = as_of or date.today()
    res = OwnershipClosureResult()
    target = repo.get_entity(target_id)
    if target is None:
        return res

    res.direct_sanctions_hit = bool(target.sanctioned)
    res.secrecy_jurisdiction_in_chain = bool(
        target.secrecy_jurisdiction or target.jurisdiction.upper() in SECRECY_JURISDICTIONS
    )
    res.unidentified_ubo_pct = float(max(0.0, min(1.0, target.unidentified_ubo_pct)))
    if target.newly_incorporated_days is not None:
        res.spv_newly_incorporated_days = int(target.newly_incorporated_days)

    # Check direct 90-day ownership transfers & PEP board control.
    direct_in = repo.get_incoming_edges(target_id)
    transfer_sum = 0.0
    for edge in direct_in:
        if edge.rel == "CONTROLS":
            owner = repo.get_entity(edge.src)
            if owner and owner.sanctioned:
                res.sanctioned_control_flag = True
            if owner and owner.pep:
                res.pep_board_control = True
        if edge.rel == "TRANSFERRED_FROM" or edge.attrs.get("is_transfer"):
            d_days = edge.attrs.get("transferred_days_ago")
            if d_days is None:
                d_days = _days_since(edge.effective_date, ref_day)
            if d_days is not None and d_days <= 90:
                transfer_sum += float(edge.pct or 0.0)
                src_ent = repo.get_entity(edge.src)
                if edge.attrs.get("prior_owner_high_risk") or (
                    src_ent
                    and (
                        src_ent.sanctioned
                        or src_ent.pep
                        or src_ent.secrecy_jurisdiction
                        or src_ent.jurisdiction.upper() in SECRECY_JURISDICTIONS
                    )
                ):
                    res.prior_owner_high_risk = True
    res.ownership_transfer_pct_90d = round(min(1.0, transfer_sum), 6)

    # Collect bounded upstream OWNS subgraph via BFS + simple-path DFS up to max_hops.
    visited_nodes: dict[str, GraphEntity] = {target_id: target}
    inbound_owns: dict[str, list[GraphEdge]] = {}
    queue: list[tuple[str, int]] = [(target_id, 0)]
    seen_bfs: set[str] = {target_id}

    while queue:
        if (time.perf_counter() - t0) * 1000.0 > budget_ms:
            res.partial_traversal = True
            res.partial_reasons.append(f"ownership budget {budget_ms}ms exceeded")
            break
        curr, depth = queue.pop(0)
        res.ownership_hop_depth = max(res.ownership_hop_depth, depth)
        if depth >= max_hops:
            # Check if unvisited deeper owners exist so we never silently truncate deep layers.
            if any(
                e.rel == "OWNS" and e.current and e.src not in visited_nodes
                for e in repo.get_incoming_edges(curr, ("OWNS",))
            ):
                res.partial_traversal = True
                res.partial_reasons.append(f"max_hops={max_hops} reached at {curr}")
            continue

        edges = [e for e in repo.get_incoming_edges(curr, ("OWNS", "CONTROLS")) if e.current]
        inbound_owns[curr] = edges
        for edge in edges:
            src_ent = repo.get_entity(edge.src)
            if src_ent is None:
                continue
            if edge.src not in visited_nodes:
                if len(visited_nodes) >= max_visited_nodes:
                    res.partial_traversal = True
                    res.partial_reasons.append(f"max_visited_nodes={max_visited_nodes} exceeded")
                    break
                visited_nodes[edge.src] = src_ent
            if src_ent.secrecy_jurisdiction or src_ent.jurisdiction.upper() in SECRECY_JURISDICTIONS:
                res.secrecy_jurisdiction_in_chain = True
            if src_ent.unidentified_ubo_pct > res.unidentified_ubo_pct:
                res.unidentified_ubo_pct = min(1.0, float(src_ent.unidentified_ubo_pct))
            if edge.src not in seen_bfs:
                seen_bfs.add(edge.src)
                queue.append((edge.src, depth + 1))

    # Cycle-safe simple-path DFS to accumulate path products (diluted stakes) + proof paths.
    node_diluted_to_target: dict[str, float] = {}
    path_count = 0

    def dfs(node_id: str, weight: float, depth: int, on_path: set[str], rev_edges: list[GraphEdge]) -> None:
        nonlocal path_count
        if (time.perf_counter() - t0) * 1000.0 > budget_ms:
            res.partial_traversal = True
            res.partial_reasons.append(f"dfs budget {budget_ms}ms exceeded")
            return
        if path_count >= max_paths:
            res.partial_traversal = True
            res.partial_reasons.append(f"max_paths={max_paths} exceeded")
            return

        if node_id != target_id:
            ent = visited_nodes.get(node_id)
            if ent and (ent.sanctioned or ent.pep or ent.soe):
                node_diluted_to_target[node_id] = min(1.0, node_diluted_to_target.get(node_id, 0.0) + weight)
                res.proof_paths.append([_edge_dict(ed) for ed in reversed(rev_edges)])
                path_count += 1

        if depth >= max_hops:
            return

        for edge in inbound_owns.get(node_id, ()):
            if edge.src in on_path:
                # Cycle detected safely; ignore cyclic back-edge rather than infinite looping.
                continue
            pct = float(edge.pct if edge.pct is not None else 0.0)
            if edge.rel == "CONTROLS" and pct <= 0.0:
                ent = visited_nodes.get(edge.src)
                if ent and ent.sanctioned:
                    res.sanctioned_control_flag = True
                if ent and ent.pep:
                    res.pep_board_control = True
                continue
            if pct <= 0.0:
                continue
            pct = min(1.0, max(0.0, pct))
            on_path.add(edge.src)
            rev_edges.append(edge)
            dfs(edge.src, weight * pct, depth + 1, on_path, rev_edges)
            rev_edges.pop()
            on_path.remove(edge.src)

    dfs(target_id, 1.0, 0, {target_id}, [])

    diluted_sanctioned = 0.0
    pep_pct = 0.0
    soe_pct = 0.0
    for uid, w in node_diluted_to_target.items():
        ent = visited_nodes.get(uid)
        if ent is None:
            continue
        if ent.sanctioned:
            diluted_sanctioned += w
        if ent.pep:
            pep_pct += w
        if ent.soe:
            soe_pct += w

    # Fixed-point OFAC/BIS 50% Rule propagation over finite visited graph.
    blocked: set[str] = {uid for uid, ent in visited_nodes.items() if ent.sanctioned}
    for _ in range(len(visited_nodes) + 1):
        added = False
        for node_id in visited_nodes:
            if node_id in blocked:
                continue
            blocked_stake = sum(
                min(1.0, max(0.0, float(e.pct or 0.0)))
                for e in inbound_owns.get(node_id, ())
                if e.rel == "OWNS" and e.src in blocked
            )
            if blocked_stake >= 0.50:
                blocked.add(node_id)
                added = True
        if not added:
            break

    ofac_direct_into_target = sum(
        min(1.0, max(0.0, float(e.pct or 0.0)))
        for e in inbound_owns.get(target_id, ())
        if e.rel == "OWNS" and e.src in blocked
    )
    if target_id in blocked or any(
        e.rel == "CONTROLS" and e.src in blocked for e in inbound_owns.get(target_id, ())
    ):
        res.sanctioned_control_flag = True

    res.aggregated_sanctioned_ownership_pct = round(min(1.0, max(diluted_sanctioned, ofac_direct_into_target)), 6)
    res.pep_ownership_pct = round(min(1.0, pep_pct), 6)
    res.soe_ownership_pct = round(min(1.0, soe_pct), 6)
    return res


def detect_contagion(
    repo: GraphRepository,
    target_id: str,
    *,
    max_hops: int = 3,
    max_visited_nodes: int = 500,
    budget_ms: float = 50.0,
    as_of: date | None = None,
) -> ContagionClosureResult:
    """Compute governance exits, director insolvencies, CoC ARR, 4th-party SPOF, and UFLPA/maritime contagion."""
    t0 = time.perf_counter()
    ref_day = as_of or date.today()
    res = ContagionClosureResult()
    target = repo.get_entity(target_id)
    if target is None:
        return res

    # 1. Direct governance, contract, and exit edges around target
    direct_edges = list(repo.get_incoming_edges(target_id)) + list(repo.get_outgoing_edges(target_id))
    coc_arr = 0.0
    subproc_fanin: dict[str, set[str]] = {}
    seen_nodes: set[str] = {target_id}

    def check_officer(ent: GraphEntity, edge: GraphEdge) -> None:
        res.officer_active_company_count = max(res.officer_active_company_count, ent.active_company_count)
        res.director_prior_insolvencies_5y = max(res.director_prior_insolvencies_5y, ent.prior_insolvencies_5y)
        if ent.disqualified:
            res.disqualified_director_present = True
            res.proof_edges.append(_edge_dict(edge))
        if ent.shared_sanctioned_address or ent.sanctioned:
            res.shared_sanctioned_address_cluster = True
            res.proof_edges.append(_edge_dict(edge))

    for edge in direct_edges:
        other_id = edge.src if edge.dst == target_id else edge.dst
        other = repo.get_entity(other_id)
        if edge.rel in ("OFFICER_EXIT", "EXITED_ROLE") or (edge.rel == "OFFICER_OF" and edge.attrs.get("exited")):
            days = edge.attrs.get("exited_days_ago")
            if days is None:
                days = _days_since(edge.effective_date, ref_day)
            role = str(edge.attrs.get("role", "")).upper()
            if days is not None and days <= 365 and (not role or role in CHIEF_ROLES):
                res.c_suite_exits_12m += 1
                res.proof_edges.append(_edge_dict(edge))
            if days is not None and days <= 180 and role in FINANCE_LEGAL_ROLES:
                res.cfo_or_gc_exit_6m += 1
        elif edge.rel in ("OFFICER_OF", "DIRECTOR_OF", "CONTROLS") and other is not None:
            check_officer(other, edge)
        elif edge.rel == "SHARES_ADDRESS" and other is not None:
            if other.sanctioned or other.shared_sanctioned_address:
                res.shared_sanctioned_address_cluster = True
                res.proof_edges.append(_edge_dict(edge))
        elif edge.rel in ("CUSTOMER_CONTRACT", "CONTRACT_COC_TERMINABLE"):
            if edge.attrs.get("coc_terminable"):
                coc_arr += float(edge.pct if edge.pct is not None else edge.attrs.get("arr_pct", 0.0))
                res.proof_edges.append(_edge_dict(edge))
        elif edge.rel == "SUPPLIER_CONTRACT" and edge.attrs.get("coc_trigger"):
            res.coc_critical_supplier_trigger = True
            res.proof_edges.append(_edge_dict(edge))

    res.coc_terminable_arr_pct = round(min(1.0, coc_arr), 6)

    # 2. Multi-hop BFS for 4th-party cyber sub-processors, UFLPA/restricted supply, and maritime sanctions
    queue: list[tuple[str, int, str]] = [(target_id, 0, "ROOT")]
    while queue:
        if (time.perf_counter() - t0) * 1000.0 > budget_ms:
            res.partial_traversal = True
            res.partial_reasons.append(f"contagion budget {budget_ms}ms exceeded")
            break
        curr, depth, kind = queue.pop(0)
        if depth >= max_hops:
            continue
        for edge in repo.get_outgoing_edges(curr):
            nxt = repo.get_entity(edge.dst)
            if nxt is None:
                continue
            if edge.rel in ("SUBPROCESSOR", "DEPENDS_ON"):
                subproc_fanin.setdefault(nxt.entity_id, set()).add(curr)
                if len(subproc_fanin[nxt.entity_id]) >= 2 and depth >= 1:
                    res.fourth_party_spof_detected = True
                    res.proof_edges.append(_edge_dict(edge))
                if nxt.critical_subprocessor or edge.attrs.get("spof"):
                    res.fourth_party_spof_detected = True
                    res.proof_edges.append(_edge_dict(edge))
                if nxt.unapproved_subprocessor or nxt.sanctioned:
                    res.unapproved_high_risk_subprocessor = True
                    res.proof_edges.append(_edge_dict(edge))
            elif edge.rel in ("SUPPLIED_BY", "SOURCED_FROM"):
                if nxt.uflpa_listed:
                    res.uflpa_entity_list_path_found = True
                    res.proof_edges.append(_edge_dict(edge))
                if nxt.restricted_supply_geo or nxt.jurisdiction.upper() in RESTRICTED_SUPPLY_JURISDICTIONS:
                    res.single_source_restricted_geo_pct = round(
                        min(1.0, res.single_source_restricted_geo_pct + float(edge.pct or 0.0)), 6
                    )
                    res.proof_edges.append(_edge_dict(edge))
            elif edge.rel in ("SHIPS_VIA", "CHARTERS", "OPERATES_VESSEL", "FLAGGED_UNDER"):
                if nxt.sanctioned_vessel or nxt.sanctioned:
                    res.sanctioned_vessel_or_flag_hop_hit = True
                    res.proof_edges.append(_edge_dict(edge))
            elif edge.rel in ("DIRECTOR_OF", "OFFICER_OF"):
                check_officer(nxt, edge)

            if nxt.entity_id not in seen_nodes:
                if len(seen_nodes) >= max_visited_nodes:
                    res.partial_traversal = True
                    res.partial_reasons.append(f"max_visited_nodes={max_visited_nodes} exceeded")
                    break
                seen_nodes.add(nxt.entity_id)
                queue.append((nxt.entity_id, depth + 1, edge.rel))

    return res


class IncrementalClosureEngine:
    """Epoch-aware closure cache invalidating only dirty k-hop neighborhoods on graph updates."""

    def __init__(self, repo: GraphRepository, *, max_hops: int = 5) -> None:
        self.repo = repo
        self.max_hops = max_hops
        self._cache: dict[str, tuple[int, OwnershipClosureResult, ContagionClosureResult]] = {}

    def get_closure(
        self,
        target_id: str,
        *,
        max_hops_ownership: int = 5,
        max_hops_contagion: int = 3,
        max_visited_nodes: int = 500,
        max_paths: int = 500,
        budget_ms: float = 50.0,
        as_of: date | None = None,
        telemetry: EngineTelemetry | None = None,
    ) -> tuple[OwnershipClosureResult, ContagionClosureResult]:
        hit = self._cache.get(target_id)
        if hit is not None and hit[0] == self.repo.epoch and as_of is None:
            if telemetry is not None:
                telemetry.record_cache(hit=True)
            return hit[1], hit[2]
        if telemetry is not None:
            telemetry.record_cache(hit=False)
        own = compute_effective_ownership(
            self.repo,
            target_id,
            max_hops=max_hops_ownership,
            max_visited_nodes=max_visited_nodes,
            max_paths=max_paths,
            budget_ms=budget_ms,
            as_of=as_of,
        )
        cont = detect_contagion(
            self.repo,
            target_id,
            max_hops=max_hops_contagion,
            max_visited_nodes=max_visited_nodes,
            budget_ms=budget_ms,
            as_of=as_of,
        )
        if as_of is None:
            self._cache[target_id] = (self.repo.epoch, own, cont)
        return own, cont

    def invalidate_on_update(self, changed_entity_ids: list[str] | set[str]) -> set[str]:
        dirty = self.repo.dirty_neighborhood(changed_entity_ids, max_hops=self.max_hops)
        for eid in dirty:
            self._cache.pop(eid, None)
        return dirty


def evaluate_entity(
    compiled: CompiledPolicyPack,
    target_id: str,
    repo: GraphRepository,
    *,
    facts_override: dict[str, Any] | None = None,
    epistemic_override: dict[str, str] | None = None,
    derived_override: dict[str, Any] | None = None,
    upstream_unavailable: set[str] | None = None,
    preset: str | None = None,
    context_overrides: dict[str, Any] | None = None,
    as_of: date | None = None,
    max_hops_ownership: int = 5,
    max_visited_nodes: int = 500,
    max_paths: int = 500,
    budget_ms: float = 50.0,
    closure_engine: IncrementalClosureEngine | None = None,
    telemetry: EngineTelemetry | None = None,
) -> AssessmentBundle:
    """Evaluate all rules in compiled pack with Belnap 4-valued safety and fail-closed invariants."""
    t0 = time.perf_counter()
    ctx = compiled.resolve_context(preset=preset, overrides=context_overrides)
    target_ent = repo.get_entity(target_id)
    target_name = target_ent.name if target_ent else target_id
    unavail = {u.upper() for u in (upstream_unavailable or set())}

    if closure_engine is not None and as_of is None:
        own, cont = closure_engine.get_closure(
            target_id,
            max_hops_ownership=max_hops_ownership,
            max_visited_nodes=max_visited_nodes,
            max_paths=max_paths,
            budget_ms=budget_ms,
            telemetry=telemetry,
        )
    else:
        own = compute_effective_ownership(
            repo,
            target_id,
            max_hops=max_hops_ownership,
            max_visited_nodes=max_visited_nodes,
            max_paths=max_paths,
            budget_ms=budget_ms,
            as_of=as_of,
        )
        cont = detect_contagion(
            repo,
            target_id,
            max_visited_nodes=max_visited_nodes,
            budget_ms=budget_ms,
            as_of=as_of,
        )

    predicate_slas: dict[str, int] = {}
    for r in compiled.pack.rules:
        for pred in compiled.referenced_predicates(r.id):
            prev = predicate_slas.get(pred)
            if prev is None or r.freshness_sla_days < prev:
                predicate_slas[pred] = r.freshness_sla_days

    claims = repo.get_claims(target_id)
    temporal = resolve_temporal_supersession(
        claims,
        as_of=as_of,
        freshness_sla_days=int(ctx.get("default_freshness_days", 180)),
        predicate_slas=predicate_slas,
    )

    facts: dict[str, Any] = dict(temporal.facts)
    epistemic: dict[str, str] = {}
    for var_key, var_type in VARIABLE_TYPES.items():
        if var_type == "belnap":
            epistemic[var_key.split(".", 1)[1]] = "UNKNOWN"
    epistemic.update(temporal.epistemic)

    if epistemic_override:
        for k, v in epistemic_override.items():
            epistemic[k] = str(v).upper()
    if facts_override:
        for k, v in facts_override.items():
            facts[k] = v

    # Any predicate whose upstream registry is unavailable degrades fail-closed to UNKNOWN
    if unavail:
        for var_key, var_type in VARIABLE_TYPES.items():
            if var_type == "belnap":
                pname = var_key.split(".", 1)[1]
                if pname.upper() in unavail or ("SANCTIONS" in unavail and "sanction" in pname):
                    epistemic[pname] = BelnapState.UNKNOWN.value

    all_required_preds: set[str] = set()
    critical_preds: set[str] = set()
    for r in compiled.pack.rules:
        if r.domain == "EPISTEMIC_INTEGRITY":
            continue
        for pred in compiled.referenced_predicates(r.id):
            all_required_preds.add(pred)
            if r.severity == "CRITICAL":
                critical_preds.add(pred)

    known_preds: set[str] = set()
    for p in all_required_preds:
        is_ep = f"epistemic.{p}" in VARIABLE_TYPES
        if is_ep:
            if epistemic.get(p, "UNKNOWN") != "UNKNOWN":
                known_preds.add(p)
        elif p in facts and facts[p] is not None:
            known_preds.add(p)

    unknown_crit_count = sum(1 for p in critical_preds if p not in known_preds)
    coverage_ratio = len(known_preds) / len(all_required_preds) if all_required_preds else 1.0

    derived: dict[str, Any] = {
        **own.model_dump(exclude={"proof_paths", "partial_traversal", "partial_reasons"}),
        **cont.model_dump(exclude={"proof_edges", "partial_traversal", "partial_reasons"}),
        "contradicted_fact_count": temporal.contradicted_fact_count,
        "temporal_polarity_reversal_count": temporal.temporal_polarity_reversal_count,
        "stale_critical_or_high_fact_count": temporal.stale_critical_or_high_fact_count,
        "unanchored_claim_count": temporal.unanchored_claim_count,
        "unknown_critical_predicate_count": unknown_crit_count,
        "graph_coverage_ratio": round(coverage_ratio, 4),
    }
    if derived_override:
        derived.update(derived_override)

    # Neutral typed snapshot so zen-engine never sees missing dict keys; UNKNOWN checks still govern truth!
    zen_facts: dict[str, Any] = dict(facts)
    for var_key in VARIABLE_TYPES:
        ns, vname = var_key.split(".", 1)
        if ns == "facts" and vname not in zen_facts:
            zen_facts[vname] = None
    env = {"ctx": ctx, "derived": derived, "facts": zen_facts, "epistemic": epistemic}

    partial_traversal = bool(own.partial_traversal or cont.partial_traversal)
    partial_reasons = list(own.partial_reasons) + list(cont.partial_reasons)

    verdicts: list[RuleVerdict] = []
    triggered_rules: list[str] = []
    hard_lock_rules: list[str] = []
    escalated_rules: list[str] = []
    unknown_rules: list[str] = []
    contradicted_rules: list[str] = []
    critical_false_clears = 0
    inv = compiled.pack.invariants

    for rule in compiled.pack.rules:
        ref_preds = compiled.referenced_predicates(rule.id)
        pred_states: dict[str, str] = {}
        ev_nodes: list[EvidenceNode] = []
        rule_reversals: list[dict[str, Any]] = []
        rule_upstream_unavail: list[str] = []

        if rule.domain == "OWNERSHIP_SANCTIONS" and "SANCTIONS" in unavail:
            rule_upstream_unavail.append("SANCTIONS")
        for pred in ref_preds:
            if pred.upper() in unavail:
                rule_upstream_unavail.append(pred)
            if pred in temporal.contradicted_predicates:
                pred_states[pred] = BelnapState.CONTRADICTED.value
            elif f"epistemic.{pred}" in VARIABLE_TYPES:
                pred_states[pred] = epistemic.get(pred, BelnapState.UNKNOWN.value)
            elif pred in facts and facts[pred] is not None:
                pred_states[pred] = BelnapState.TRUE.value
            else:
                pred_states[pred] = BelnapState.UNKNOWN.value

            for sp in temporal.spans_by_predicate.get(pred, ()):
                ev_nodes.append(
                    EvidenceNode(
                        doc_id=sp.doc_id,
                        source_name=sp.source_name,
                        effective_date=sp.effective_date.isoformat() if sp.effective_date else None,
                        authority_rank=sp.authority_rank,
                        quote_span=sp.quote_span,
                        char_start=sp.char_start,
                        char_end=sp.char_end,
                        span_verified=True,
                        graph_path_edges=sp.graph_path_edges,
                    )
                )
            for rev in temporal.reversals:
                if rev["predicate"] == pred:
                    rule_reversals.append(rev)

        graph_paths: list[list[ProofEdge]] = []
        if rule.domain == "OWNERSHIP_SANCTIONS" and own.proof_paths:
            graph_paths = [[ProofEdge(**pe) for pe in path] for path in own.proof_paths]
        elif rule.graph_query and cont.proof_edges:
            graph_paths = [[ProofEdge(**pe) for pe in cont.proof_edges[:10]]]

        has_contradiction = any(st == BelnapState.CONTRADICTED.value for st in pred_states.values())
        has_unknown_pred = any(st == BelnapState.UNKNOWN.value for st in pred_states.values())
        rule_partial = partial_traversal and (rule.graph_query is not None)
        if rule_upstream_unavail:
            has_unknown_pred = True

        belnap_state: BelnapState
        action: PolicyAction
        triggered: bool
        reason: str
        zen_trace: dict[str, Any] = {}

        if has_contradiction:
            belnap_state = BelnapState.CONTRADICTED
            action = rule.contradiction_behavior
            if inv.forbid_auto_clear_on_contradicted and action == "AUTO_CLEAR":
                action = "SOFT_ESCALATE"
            triggered = True
            keys = [k for k, v in pred_states.items() if v == "CONTRADICTED"]
            reason = f"CONTRADICTED primary sources on {', '.join(keys)}"
        else:
            fired, zen_trace = compiled.evaluate_rule(rule.id, env)
            if fired and not rule_upstream_unavail:
                belnap_state = BelnapState.TRUE
                action = rule.action
                triggered = True
                reason = f"Condition '{rule.condition}' evaluated TRUE"
            elif has_unknown_pred or rule_partial or rule_upstream_unavail:
                belnap_state = BelnapState.UNKNOWN
                action = rule.unknown_behavior
                if rule.severity in inv.forbid_auto_clear_on_unknown_severities and action == "AUTO_CLEAR":
                    action = "SOFT_ESCALATE"
                triggered = action != "AUTO_CLEAR"
                why: list[str] = []
                if rule_upstream_unavail:
                    why.append(f"UPSTREAM_UNAVAILABLE({','.join(rule_upstream_unavail)})")
                if rule_partial:
                    why.append("PARTIAL_TRAVERSAL")
                if has_unknown_pred:
                    unk = [k for k, v in pred_states.items() if v == "UNKNOWN"]
                    if unk:
                        why.append(f"missing/stale={','.join(unk)}")
                reason = f"UNKNOWN fail-closed ({'; '.join(why) or 'incomplete'}) -> {action}"
            else:
                belnap_state = BelnapState.FALSE
                action = "AUTO_CLEAR"
                triggered = False
                reason = "All predicates verified and condition FALSE"

        # Final hard invariant audit
        if (
            rule.severity in inv.forbid_auto_clear_on_unknown_severities
            and belnap_state in (BelnapState.UNKNOWN, BelnapState.CONTRADICTED)
            and action == "AUTO_CLEAR"
        ):
            critical_false_clears += 1
            action = "SOFT_ESCALATE"
            triggered = True

        if triggered:
            triggered_rules.append(rule.id)
        if action == "HARD_LOCK":
            hard_lock_rules.append(rule.id)
        elif action == "SOFT_ESCALATE":
            escalated_rules.append(rule.id)
        if belnap_state == BelnapState.UNKNOWN:
            unknown_rules.append(rule.id)
        elif belnap_state == BelnapState.CONTRADICTED:
            contradicted_rules.append(rule.id)

        verdicts.append(
            RuleVerdict(
                rule_id=rule.id,
                domain=rule.domain,
                title=rule.title,
                severity=rule.severity,
                belnap_state=belnap_state,
                triggered=triggered,
                action=action,
                reason=reason,
                matched_frameworks=list(rule.frameworks),
                zen_trace=zen_trace,
                proof_tree=ProofTree(
                    predicates=pred_states,
                    evidence=ev_nodes,
                    graph_paths=graph_paths,
                    partial_traversal=rule_partial,
                    partial_reasons=partial_reasons if rule_partial else [],
                    upstream_unavailable=rule_upstream_unavail,
                    reversals=rule_reversals,
                ),
                remediation_playbook=list(rule.remediation_playbook),
            )
        )

    gate: PolicyAction = "AUTO_CLEAR"
    for v in verdicts:
        if ACTION_RANK[v.action] > ACTION_RANK[gate]:
            gate = v.action

    latency_ms = round((time.perf_counter() - t0) * 1000.0, 3)
    if telemetry is not None:
        telemetry.record_assessment(
            latency_ms=latency_ms,
            gate=gate,
            belnap_states=[v.belnap_state.value for v in verdicts],
            critical_false_clears=critical_false_clears,
            partial_traversal=partial_traversal,
            upstream_degraded=bool(unavail),
            unanchored_count=temporal.unanchored_claim_count,
        )

    return AssessmentBundle(
        bundle_id=f"asmt_{uuid.uuid4().hex[:16]}",
        target_id=target_id,
        target_name=target_name,
        evaluated_at=datetime.now(UTC).isoformat(),
        policy_pack_id=compiled.pack.policy_pack.id,
        policy_pack_version=compiled.pack.policy_pack.version,
        policy_pack_sha256=compiled.sha256,
        preset=preset,
        context=ctx,
        gate=gate,
        triggered_rules=triggered_rules,
        hard_lock_rules=hard_lock_rules,
        escalated_rules=escalated_rules,
        unknown_rules=unknown_rules,
        contradicted_rules=contradicted_rules,
        verdicts=verdicts,
        derived=derived,
        epistemic_summary={
            "contradicted_fact_count": temporal.contradicted_fact_count,
            "temporal_polarity_reversal_count": temporal.temporal_polarity_reversal_count,
            "stale_critical_or_high_fact_count": temporal.stale_critical_or_high_fact_count,
            "unanchored_claim_count": temporal.unanchored_claim_count,
            "unknown_critical_predicate_count": unknown_crit_count,
            "graph_coverage_ratio": round(coverage_ratio, 4),
            "reversals": temporal.reversals,
            "unanchored_claims": temporal.unanchored_claims,
            "upstream_unavailable": sorted(unavail),
        },
        eval_latency_ms=latency_ms,
        partial_traversal=partial_traversal,
        critical_false_clears=critical_false_clears,
    )
