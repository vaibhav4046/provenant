"""Hexagonal architecture ports, indexed in-memory/delta-overlay repositories, and resilient source clients."""

from __future__ import annotations

import asyncio
import hashlib
import random
import time
from collections import defaultdict, deque
from collections.abc import Awaitable, Callable, Sequence
from datetime import date
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, Field

from ..epistemic.belnap import BelnapState, FactClaim, claim_idempotency_key


class GraphEntity(BaseModel):
    entity_id: str
    name: str = ""
    entity_type: str = "Company"
    jurisdiction: str = ""
    sanctioned: bool = False
    sanctions_lists: list[str] = Field(default_factory=list)
    pep: bool = False
    soe: bool = False
    disqualified: bool = False
    prior_insolvencies_5y: int = 0
    active_company_count: int = 0
    shared_sanctioned_address: bool = False
    newly_incorporated_days: int | None = None
    secrecy_jurisdiction: bool = False
    unidentified_ubo_pct: float = 0.0
    restricted_supply_geo: bool = False
    uflpa_listed: bool = False
    sanctioned_vessel: bool = False
    critical_subprocessor: bool = False
    unapproved_subprocessor: bool = False
    attrs: dict[str, Any] = Field(default_factory=dict)


class GraphEdge(BaseModel):
    src: str
    rel: str
    dst: str
    pct: float = 0.0
    effective_date: date | None = None
    current: bool = True
    authority_rank: int = 8
    doc_id: str = ""
    quote_span: str = ""
    attrs: dict[str, Any] = Field(default_factory=dict)


class SourceLookupResult(BaseModel):
    source: str
    entity_id: str
    state: BelnapState
    reason: str = ""
    claims: list[FactClaim] = Field(default_factory=list)
    latency_ms: float = 0.0


@runtime_checkable
class GraphRepository(Protocol):
    @property
    def epoch(self) -> int: ...

    def get_entity(self, entity_id: str) -> GraphEntity | None: ...

    def get_incoming_edges(self, dst_id: str, rels: frozenset[str] | None = None) -> list[GraphEdge]: ...

    def get_outgoing_edges(self, src_id: str, rels: frozenset[str] | None = None) -> list[GraphEdge]: ...

    def get_claims(self, entity_id: str, predicate: str | None = None) -> list[FactClaim]: ...

    def upsert_entity(self, entity: GraphEntity) -> None: ...

    def upsert_edge(self, edge: GraphEdge) -> bool: ...

    def upsert_claim(self, claim: FactClaim) -> bool: ...


@runtime_checkable
class PolicyStore(Protocol):
    def get_by_sha256(self, sha256: str) -> Any: ...

    def put_pack(self, raw_text: str, fmt: str = "yaml") -> tuple[str, Any]: ...


@runtime_checkable
class RuleRuntime(Protocol):
    def evaluate_rule(self, rule_id: str, env: dict[str, Any]) -> tuple[bool, dict[str, Any]]: ...


@runtime_checkable
class EvidenceSourceClient(Protocol):
    async def fetch_claims(self, entity_id: str) -> list[FactClaim]: ...


@runtime_checkable
class AuditLedgerStore(Protocol):
    def append_bundle(self, bundle: Any) -> dict[str, Any]: ...

    def verify_bundle(self, bundle_id: str) -> dict[str, Any]: ...

    def verify_chain(self) -> dict[str, Any]: ...


def _edge_idempotency_key(edge: GraphEdge) -> str:
    raw = "|".join([
        edge.src.strip(),
        edge.rel.strip().upper(),
        edge.dst.strip(),
        str(edge.effective_date or ""),
        f"{edge.pct:.6f}",
        str(edge.current),
    ])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()


class InMemoryGraphRepository:
    """Idempotent graph store mirroring HydraDB entity and ownership indexes."""

    def __init__(self) -> None:
        self._entities: dict[str, GraphEntity] = {}
        self._edges_in: dict[str, list[GraphEdge]] = defaultdict(list)
        self._edges_out: dict[str, list[GraphEdge]] = defaultdict(list)
        self._edge_keys: set[str] = set()
        self._claims_by_entity: dict[str, list[FactClaim]] = defaultdict(list)
        self._claims_by_ep: dict[tuple[str, str], list[FactClaim]] = defaultdict(list)
        self._claim_keys: set[str] = set()
        self._epoch = 0

    @property
    def epoch(self) -> int:
        return self._epoch

    def entity_ids(self) -> list[str]:
        return list(self._entities.keys())

    def get_entity(self, entity_id: str) -> GraphEntity | None:
        return self._entities.get(entity_id)

    def upsert_entity(self, entity: GraphEntity) -> None:
        self._entities[entity.entity_id] = entity
        self._epoch += 1

    def upsert_edge(self, edge: GraphEdge) -> bool:
        key = _edge_idempotency_key(edge)
        if key in self._edge_keys:
            return False
        self._edge_keys.add(key)
        self._edges_in[edge.dst].append(edge)
        self._edges_out[edge.src].append(edge)
        self._epoch += 1
        return True

    def upsert_claim(self, claim: FactClaim) -> bool:
        key = claim_idempotency_key(
            entity_id=claim.entity_id,
            doc_id=claim.doc_id,
            char_start=claim.char_start,
            char_end=claim.char_end,
            predicate=claim.predicate,
            value=claim.value,
            polarity=claim.polarity,
        )
        if key in self._claim_keys:
            return False
        self._claim_keys.add(key)
        self._claims_by_entity[claim.entity_id].append(claim)
        self._claims_by_ep[(claim.entity_id, claim.predicate)].append(claim)
        self._epoch += 1
        return True

    def get_incoming_edges(self, dst_id: str, rels: frozenset[str] | None = None) -> list[GraphEdge]:
        edges = self._edges_in.get(dst_id, ())
        if rels is None:
            return list(edges)
        return [e for e in edges if e.rel.upper() in rels]

    def get_outgoing_edges(self, src_id: str, rels: frozenset[str] | None = None) -> list[GraphEdge]:
        edges = self._edges_out.get(src_id, ())
        if rels is None:
            return list(edges)
        return [e for e in edges if e.rel.upper() in rels]

    def get_claims(self, entity_id: str, predicate: str | None = None) -> list[FactClaim]:
        if predicate is not None:
            return list(self._claims_by_ep.get((entity_id, predicate), ()))
        return list(self._claims_by_entity.get(entity_id, ()))

    def dirty_neighborhood(self, seed_ids: Sequence[str], max_hops: int = 5) -> set[str]:
        """Compute affected entity IDs within `max_hops` downstream (parent -> child) and upstream."""
        visited: set[str] = set()
        q: deque[tuple[str, int]] = deque((s, 0) for s in seed_ids)
        while q:
            nid, hop = q.popleft()
            if nid in visited:
                continue
            visited.add(nid)
            if hop >= max_hops:
                continue
            for e in self._edges_out.get(nid, ()):
                if e.dst not in visited:
                    q.append((e.dst, hop + 1))
            for e in self._edges_in.get(nid, ()):
                if e.src not in visited:
                    q.append((e.src, hop + 1))
        return visited


class DeltaOverlayGraphRepository:
    """Strict read-only sandbox overlay over a canonical GraphRepository. Never mutates base state."""

    def __init__(
        self,
        base: GraphRepository,
        *,
        entities_patch: Sequence[GraphEntity] = (),
        edges_add: Sequence[GraphEdge] = (),
        claims_add: Sequence[FactClaim] = (),
    ) -> None:
        self._base = base
        self._entities_patch = {e.entity_id: e for e in entities_patch}
        self._edges_in_add: dict[str, list[GraphEdge]] = defaultdict(list)
        self._edges_out_add: dict[str, list[GraphEdge]] = defaultdict(list)
        for edge in edges_add:
            self._edges_in_add[edge.dst].append(edge)
            self._edges_out_add[edge.src].append(edge)
        self._claims_add: dict[str, list[FactClaim]] = defaultdict(list)
        for c in claims_add:
            self._claims_add[c.entity_id].append(c)

    @property
    def epoch(self) -> int:
        return self._base.epoch + 1

    def get_entity(self, entity_id: str) -> GraphEntity | None:
        return self._entities_patch.get(entity_id) or self._base.get_entity(entity_id)

    def get_incoming_edges(self, dst_id: str, rels: frozenset[str] | None = None) -> list[GraphEdge]:
        base = self._base.get_incoming_edges(dst_id, rels)
        extra = [e for e in self._edges_in_add.get(dst_id, ()) if rels is None or e.rel.upper() in rels]
        return [*base, *extra]

    def get_outgoing_edges(self, src_id: str, rels: frozenset[str] | None = None) -> list[GraphEdge]:
        base = self._base.get_outgoing_edges(src_id, rels)
        extra = [e for e in self._edges_out_add.get(src_id, ()) if rels is None or e.rel.upper() in rels]
        return [*base, *extra]

    def get_claims(self, entity_id: str, predicate: str | None = None) -> list[FactClaim]:
        base = self._base.get_claims(entity_id, predicate)
        extra = [
            c
            for c in self._claims_add.get(entity_id, ())
            if predicate is None or c.predicate == predicate
        ]
        return [*base, *extra]

    def upsert_entity(self, entity: GraphEntity) -> None:
        raise PermissionError("DeltaOverlayGraphRepository is read-only; cannot mutate canonical graph")

    def upsert_edge(self, edge: GraphEdge) -> bool:
        raise PermissionError("DeltaOverlayGraphRepository is read-only; cannot mutate canonical graph")

    def upsert_claim(self, claim: FactClaim) -> bool:
        raise PermissionError("DeltaOverlayGraphRepository is read-only; cannot mutate canonical graph")


class ResilientSourceClient:
    """Circuit breaker + bounded timeout + exponential backoff with jitter. Never returns false-clean on outage."""

    def __init__(
        self,
        name: str,
        fetcher: Callable[[str], Awaitable[list[FactClaim]]],
        *,
        timeout_s: float = 2.0,
        max_retries: int = 2,
        base_delay_s: float = 0.05,
        failure_threshold: int = 3,
        recovery_timeout_s: float = 30.0,
    ) -> None:
        self.name = name
        self._fetcher = fetcher
        self._timeout_s = timeout_s
        self._max_retries = max_retries
        self._base_delay_s = base_delay_s
        self._failure_threshold = failure_threshold
        self._recovery_timeout_s = recovery_timeout_s
        self._failures = 0
        self._opened_at: float | None = None

    @property
    def circuit_open(self) -> bool:
        if self._opened_at is None:
            return False
        return not time.monotonic() - self._opened_at >= self._recovery_timeout_s

    async def lookup(self, entity_id: str) -> SourceLookupResult:
        t0 = time.perf_counter()
        if self.circuit_open:
            return SourceLookupResult(
                source=self.name,
                entity_id=entity_id,
                state=BelnapState.UNKNOWN,
                reason="UPSTREAM_UNAVAILABLE:circuit_open",
                latency_ms=(time.perf_counter() - t0) * 1000.0,
            )

        last_err = "unknown"
        for attempt in range(self._max_retries + 1):
            try:
                claims = await asyncio.wait_for(self._fetcher(entity_id), timeout=self._timeout_s)
                self._failures = 0
                self._opened_at = None
                return SourceLookupResult(
                    source=self.name,
                    entity_id=entity_id,
                    state=BelnapState.TRUE,
                    claims=claims,
                    latency_ms=(time.perf_counter() - t0) * 1000.0,
                )
            except Exception as exc:  # noqa: BLE001 - intentional fail-closed Belnap degradation
                last_err = type(exc).__name__
                if attempt < self._max_retries:
                    jitter = random.uniform(0.0, self._base_delay_s * 0.5)
                    await asyncio.sleep(self._base_delay_s * (2**attempt) + jitter)

        self._failures += 1
        if self._failures >= self._failure_threshold:
            self._opened_at = time.monotonic()
        return SourceLookupResult(
            source=self.name,
            entity_id=entity_id,
            state=BelnapState.UNKNOWN,
            reason=f"UPSTREAM_UNAVAILABLE:{last_err}",
            latency_ms=(time.perf_counter() - t0) * 1000.0,
        )
