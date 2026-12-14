"""Integration on live HydraDB: chronological ingestion supersedes stale facts; as_of reads the past."""

from __future__ import annotations

import pytest

from provenant.graph_store import edges_around, open_graph
from tests.fixtures_graph import A1, A2, A3, load_fixture

pytestmark = pytest.mark.hydradb


async def test_newer_article_supersedes_ceo_and_history_is_kept(namespace, tmp_path) -> None:  # type: ignore[no-untyped-def]
    async with open_graph(namespace) as g:
        # deliberately shuffled input: load_graph must sort by publication time itself
        stats = await load_fixture(g, tmp_path, [A3, A1, A2])
        assert stats["loaded_articles"] == 3
        assert stats["insert_warnings"].get("relation_superseded", 0) >= 1

        current = await g.relations.list(to_entity="organization:nimbus-robotics", type="CEO_OF")
        assert [r.from_entity for r in current.items] == ["person:lee-park"]

        everything = await g.relations.list(
            to_entity="organization:nimbus-robotics", type="CEO_OF", include_invalidated=True
        )
        old = [r for r in everything.items if not r.is_current]
        assert [r.from_entity for r in old] == ["person:dana-ortiz"]
        assert old[0].event_time is not None and old[0].event_time.date().isoformat() == "2023-01-05"

        before = await g.retrieve("chief executive of Nimbus Robotics", as_of="2023-03-01", depth=2)
        after = await g.retrieve("chief executive of Nimbus Robotics", depth=2)
        assert "Dana Ortiz -[CEO_OF]-> Nimbus Robotics" in before.context
        assert "Lee Park -[CEO_OF]-> Nimbus Robotics" not in before.context
        assert "Lee Park -[CEO_OF]-> Nimbus Robotics" in after.context
        assert "Dana Ortiz -[CEO_OF]-> Nimbus Robotics" not in after.context


async def test_edges_around_marks_superseded_edges_from_hydradb(namespace, tmp_path) -> None:  # type: ignore[no-untyped-def]
    async with open_graph(namespace) as g:
        await load_fixture(g, tmp_path)
        edges = await edges_around(g, ["organization:nimbus-robotics"])
        ceo = {(e["src"], e["current"]) for e in edges if e["rel"] == "CEO_OF"}
        assert ceo == {("person:lee-park", True), ("person:dana-ortiz", False)}
        times = [str(e["event_time"]) for e in edges]
        assert times == sorted(times), "edges are returned in event-time order"


async def test_reingest_is_idempotent(namespace, tmp_path) -> None:  # type: ignore[no-untyped-def]
    async with open_graph(namespace) as g:
        await load_fixture(g, tmp_path)
        c1 = (await g.readiness()).counts
        await load_fixture(g, tmp_path)
        c2 = (await g.readiness()).counts
        assert c1 == c2
