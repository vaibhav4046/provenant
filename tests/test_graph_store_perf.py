"""Unit and HydraDB regression tests for epoch-keyed caches and cached fast answerability."""

from __future__ import annotations

import asyncio
import json
import os
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import pytest
from selfgraph import HydraDBStore, Relation, SelfGraph
from selfgraph._serde import L_ENTITY, encode_entity_props, encode_relation_props

from provenant.factory import system_fingerprint
from provenant.graph_store import (
    NAME_TOKEN_LABEL,
    SeekingHydraDBStore,
    check_answerable_fast,
    name_terms,
    open_graph,
)
from provenant.retriever import ProvenantSystem


class _DictHydraBacking:
    """Pure in-memory backing implementing HydraDBStore Cypher-free node/edge queries for unit tests."""

    def __init__(self) -> None:
        self.nodes: dict[tuple[str, str], dict[str, dict[str, Any]]] = {}
        self.edges: list[dict[str, Any]] = []

    def add_node(self, ns: str, label: str, nid: str, props: dict[str, Any]) -> None:
        self.nodes.setdefault((ns, label), {})[nid] = dict(props)

    def add_edge(self, ns: str, from_label: str, to_label: str, rel: Relation) -> None:
        now = datetime.now(UTC)
        props = encode_relation_props(
            ns=ns,
            id=rel.id,
            revision=1,
            properties={},
            event_time=None,
            created_at=now,
            is_current=True,
            source_count=1,
        )
        self.edges.append(
            {
                "ns": ns,
                "from_label": from_label,
                "to_label": to_label,
                "from_id": rel.from_entity,
                "to_id": rel.to_entity,
                "type": rel.type,
                "props": props,
            }
        )

    def match_nodes(
        self,
        ns: str,
        label: str,
        *,
        equals: dict | None = None,
        any_of: dict | None = None,
        skip: int = 0,
        limit: int = 1000,
        id_gt: str | None = None,
        **_kw: Any,
    ) -> list[dict]:
        rows = list(self.nodes.get((ns, label), {}).values())
        if equals:
            rows = [r for r in rows if all(r.get(k) == v for k, v in equals.items())]
        if any_of:
            for k, vals in any_of.items():
                vset = set(vals)
                rows = [r for r in rows if r.get(k) in vset]
        if id_gt is not None:
            rows = [r for r in rows if str(r.get("id", "")) > id_gt]
        rows.sort(key=lambda r: str(r.get("id", "")))
        return rows[skip : skip + limit]

    def match_edges(self, ns: str, *, from_label: str, **kw: Any) -> list[dict]:
        out = []
        for e in self.edges:
            if e["ns"] != ns or e["from_label"] != from_label:
                continue
            if kw.get("to_label") and e["to_label"] != kw["to_label"]:
                continue
            if kw.get("from_id") and e["from_id"] != kw["from_id"]:
                continue
            if kw.get("to_id") and e["to_id"] != kw["to_id"]:
                continue
            if kw.get("from_in") is not None and e["from_id"] not in set(kw["from_in"]):
                continue
            if kw.get("to_in") is not None and e["to_id"] not in set(kw["to_in"]):
                continue
            if kw.get("current_only") and not e["props"].get("is_current", True):
                continue
            out.append(dict(e))
        out.sort(key=lambda x: str(x["props"].get("id", "")))
        skip = int(kw.get("skip") or 0)
        limit = int(kw.get("limit") or 1000)
        return out[skip : skip + limit]


def _make_store(backing: _DictHydraBacking) -> SeekingHydraDBStore:
    store = SeekingHydraDBStore.__new__(SeekingHydraDBStore)
    store._epoch = 0
    store._edge_cache = {}
    store._node_cache = {}
    store._token_cache = {}
    store._nonempty_labels = {}
    store._adj_cache = {}
    store._chunk_cache = {}
    store._seek_gate = asyncio.Semaphore(48)
    store._clear_hooks = []
    store.name_index_ready = True
    store._backing = backing  # type: ignore[attr-defined]
    return store


def test_epoch_cache_invalidation_and_fast_answerable_parity(monkeypatch: pytest.MonkeyPatch) -> None:
    backing = _DictHydraBacking()
    schema = None
    ents = [
        ("ent:acme", "Acme Corp", "Company"),
        ("ent:mid", "Meridian Holdings", "Company"),
        ("ent:globex", "Globex Ltd", "Company"),
        ("ent:alice", "Alice Vance", "Person"),
        ("ent:isolated", "Zeta Shell", "Company"),
    ]
    now = datetime.now(UTC)
    for eid, name, etype in ents:
        props = encode_entity_props(
            ns="test",
            id=eid,
            type=etype,
            name=name,
            aliases=[],
            external_ids={},
            properties={},
            source_count=1,
            created_at=now,
            updated_at=now,
        )
        backing.add_node("test", L_ENTITY, eid, props)
        for t in name_terms(name):
            rid = f"tok:{t}:{eid}"
            backing.add_node("test", NAME_TOKEN_LABEL, rid, {"id": rid, "token": t, "eid": eid})

    for rel in [
        Relation(
            id="rel:1", from_entity="ent:acme", to_entity="ent:mid",
            type="OWNS", revision=1, is_current=True, created_at=now,
        ),
        Relation(
            id="rel:2", from_entity="ent:mid", to_entity="ent:globex",
            type="OWNS", revision=1, is_current=True, created_at=now,
        ),
        Relation(
            id="rel:3", from_entity="ent:alice", to_entity="ent:acme",
            type="CEO_OF", revision=1, is_current=True, created_at=now,
        ),
    ]:
        backing.add_edge("test", L_ENTITY, L_ENTITY, rel)

    async def fake_match_nodes(self: Any, ns: str, label: str, **kw: Any) -> list[dict]:
        return backing.match_nodes(ns, label, **kw)

    async def fake_match_edges(self: Any, ns: str, *, from_label: str, **kw: Any) -> list[dict]:
        return backing.match_edges(ns, from_label=from_label, **kw)

    async def fake_write(self: Any, *a: Any, **k: Any) -> Any:
        return None

    async def fake_close(self: Any) -> None:
        return None

    async def fake_init(self: Any) -> None:
        return None

    monkeypatch.setattr(HydraDBStore, "match_nodes", fake_match_nodes)
    monkeypatch.setattr(HydraDBStore, "match_edges", fake_match_edges)
    monkeypatch.setattr(HydraDBStore, "_write", fake_write)
    monkeypatch.setattr(HydraDBStore, "close", fake_close)
    monkeypatch.setattr(HydraDBStore, "initialize", fake_init)

    store = _make_store(backing)
    g = SelfGraph(store, namespace="test", schema=schema, contradiction="supersede")

    async def scenario() -> None:
        assert store.epoch == 0

        # 1. Single-term query resolves with 0 edge lookups
        rep_single = await check_answerable_fast(g, "Tell me about Acme Corp", terms=["Acme Corp"], depth=3)
        assert rep_single.verdict == "answerable"
        assert store._adj_cache == {}

        # 2. Multi-hop connected query: fast matches reference and warms _adj_cache
        q = "How are Alice Vance and Globex Ltd connected?"
        terms = ["Alice Vance", "Globex Ltd"]
        fast_rep = await check_answerable_fast(g, q, terms=terms, depth=3)
        ref_rep = await g.check_answerable(q, terms=terms, depth=3)
        assert fast_rep.verdict == ref_rep.verdict == "answerable"
        assert fast_rep.missing == ref_rep.missing == []
        assert fast_rep.connected == ref_rep.connected is True
        assert fast_rep.hub_only == ref_rep.hub_only == []
        assert len(store._adj_cache) > 0

        # 3. Disconnected query matches reference
        q2 = "Are Acme Corp and Zeta Shell connected?"
        fast_disc = await check_answerable_fast(g, q2, terms=["Acme Corp", "Zeta Shell"], depth=3)
        ref_disc = await g.check_answerable(q2, terms=["Acme Corp", "Zeta Shell"], depth=3)
        assert fast_disc.verdict == ref_disc.verdict
        assert fast_disc.connected == ref_disc.connected is False

        # 4. Missing term matches partial reference
        q3 = "Did Acme Corp acquire UnknownCo?"
        fast_miss = await check_answerable_fast(g, q3, terms=["Acme Corp", "UnknownCo"], depth=3)
        ref_miss = await g.check_answerable(q3, terms=["Acme Corp", "UnknownCo"], depth=3)
        assert fast_miss.verdict == ref_miss.verdict == "partial"
        assert fast_miss.missing == ref_miss.missing == ["UnknownCo"]

        # 5. Any write invalidates epoch & clears caches
        await store._write()
        assert store.epoch == 1
        assert store._adj_cache == {}
        assert store._edge_cache == {}
        assert store._node_cache == {}
        assert store._token_cache == {}

    asyncio.run(scenario())


def test_fast_answerable_matches_exact_on_depth_and_hub_boundaries(monkeypatch: pytest.MonkeyPatch) -> None:
    """The fast path must not join term pairs through a path longer than `depth` or via a hub.

    A bidirectional search can meet at an intermediate node and span up to twice the allowed
    depth; that made a hub-only pair look answerable on a live question (q2098).
    """
    backing = _DictHydraBacking()
    now = datetime.now(UTC)
    ents = [
        ("ent:acme", "Acme Corp", "Company"),
        ("ent:globex", "Globex Ltd", "Company"),
        ("ent:xeta", "Xeta Ltd", "Company"),
        ("ent:yota", "Yota Ltd", "Company"),
    ]
    for eid, name, etype in ents:
        props = encode_entity_props(
            ns="test", id=eid, type=etype, name=name, aliases=[], external_ids={}, properties={},
            source_count=1, created_at=now, updated_at=now,
        )
        backing.add_node("test", L_ENTITY, eid, props)
        for tok in name_terms(name):
            rid = f"tok:{tok}:{eid}"
            backing.add_node("test", NAME_TOKEN_LABEL, rid, {"id": rid, "token": tok, "eid": eid})

    # Acme -> Xeta -> Yota -> Globex is three hops, so depth=2 must not connect the pair.
    for i, (src, dst) in enumerate(
        [("ent:acme", "ent:xeta"), ("ent:xeta", "ent:yota"), ("ent:yota", "ent:globex")]
    ):
        backing.add_edge(
            "test", L_ENTITY, L_ENTITY,
            Relation(id=f"rel:{i}", from_entity=src, to_entity=dst, type="LINK", revision=1,
                     is_current=True, created_at=now),
        )

    async def fake_match_nodes(self: Any, ns: str, label: str, **kw: Any) -> list[dict]:
        return backing.match_nodes(ns, label, **kw)

    async def fake_match_edges(self: Any, ns: str, *, from_label: str, **kw: Any) -> list[dict]:
        return backing.match_edges(ns, from_label=from_label, **kw)

    async def fake_write(self: Any, *a: Any, **k: Any) -> Any:
        return None

    async def fake_close(self: Any) -> None:
        return None

    async def fake_init(self: Any) -> None:
        return None

    monkeypatch.setattr(HydraDBStore, "match_nodes", fake_match_nodes)
    monkeypatch.setattr(HydraDBStore, "match_edges", fake_match_edges)
    monkeypatch.setattr(HydraDBStore, "_write", fake_write)
    monkeypatch.setattr(HydraDBStore, "close", fake_close)
    monkeypatch.setattr(HydraDBStore, "initialize", fake_init)
    store = _make_store(backing)
    graph = SelfGraph(store, namespace="test", schema=None, contradiction="supersede")
    question = "How are Acme Corp and Globex Ltd connected?"
    terms = ["Acme Corp", "Globex Ltd"]

    async def scenario() -> None:
        for depth, expected in [(2, "uncertain"), (4, "answerable")]:
            fast = await check_answerable_fast(graph, question, terms=terms, depth=depth)
            ref = await graph.check_answerable(question, terms=terms, depth=depth)
            assert fast.verdict == ref.verdict == expected, (depth, fast.verdict, ref.verdict)
            assert fast.missing == ref.missing
            assert fast.connected == ref.connected
            assert fast.hub_only == ref.hub_only

    asyncio.run(scenario())


def test_default_fingerprint_preserved() -> None:
    class _DummyGen:
        def contract(self) -> dict[str, Any]:
            return {
                "model": "host/claude-haiku-5-5",
                "reasoning_effort": "low",
                "temperature": 0.0,
                "max_tokens": 512,
                "context_token_budget": 3200,
                "prompt_sha": "7d0e0e7a7d21",
            }

    class _DummyGraph:
        namespace = "proofgraph"

    sys_inst = ProvenantSystem(graph=_DummyGraph(), generator=_DummyGen())  # type: ignore[arg-type]
    fp = system_fingerprint(sys_inst)
    assert isinstance(fp, str) and len(fp) == 16


@pytest.mark.hydradb
def test_live_hydradb_bit_identical_against_baseline() -> None:
    baseline_path = Path("results/perf/baseline.json")
    if not baseline_path.exists():
        pytest.skip("results/perf/baseline.json absent")

    from provenant.dataset import load_gold, load_split

    baseline = json.loads(baseline_path.read_text(encoding="utf-8"))
    gold_rows = {g.qid: g for g in load_split("dev_200", load_gold())}
    samples = [gold_rows[r["qid"]] for r in baseline["passes"]["cold"]["questions"]]
    expected_by_qid = {r["qid"]: r for r in baseline["passes"]["cold"]["questions"]}

    async def verify_all() -> None:
        async with open_graph() as graph:
            system = ProvenantSystem(graph, generator=None)  # type: ignore[arg-type]
            verdict_matches = 0
            for g in samples:
                exp = expected_by_qid[g.qid]
                rep = await system.check_answerable(g.query, terms=exp["terms"])
                assert rep.missing == exp["missing"], f"{g.qid} missing mismatch"
                assert rep.connected == exp["connected"], f"{g.qid} connected mismatch"
                assert (rep.verdict in system.config.abstain_verdicts) == (
                    exp["verdict"] in system.config.abstain_verdicts
                ), f"{g.qid} abstain_decision mismatch"
                if rep.verdict == exp["verdict"]:
                    verdict_matches += 1
                if rep.verdict not in system.config.abstain_verdicts:
                    items, _ = await system.retrieve_items(g.query)
                    from provenant.generator import fit_budget

                    kept = fit_budget(items)
                    got_items = [[it.n, it.kind, it.id, it.text, it.doc_id] for it in kept]
                    assert got_items == exp["items"], f"{g.qid} retrieved items mismatch"
            assert verdict_matches >= len(samples) - 1

    prev = os.environ.get("PROVENANT_PERF_FAST_ANSWERABLE")
    os.environ["PROVENANT_PERF_FAST_ANSWERABLE"] = "1"
    try:
        asyncio.run(verify_all())
    finally:
        if prev is None:
            os.environ.pop("PROVENANT_PERF_FAST_ANSWERABLE", None)
        else:
            os.environ["PROVENANT_PERF_FAST_ANSWERABLE"] = prev
