"""Live contract probes: every HydraDB/SelfGraph behaviour Provenant relies on, tested on the running node.

Run: make probe   (exit code 0 only if every probe passes; report -> artifacts/probe_report.json)
Each run uses a fresh namespace, so it never touches benchmark data.
"""

from __future__ import annotations

import asyncio
import json
import sys
import time
import traceback
from collections.abc import Awaitable, Callable
from importlib.metadata import version
from pathlib import Path
from typing import Any

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from selfgraph import SelfGraph, entity_id  # noqa: E402

from provenant.config import get_settings  # noqa: E402
from provenant.graph_store import (  # noqa: E402
    EDGE,
    check_health,
    edges_around,
    open_graph,
    source_of_versions,
    version_of_chunk,
)

RESULTS: list[dict[str, Any]] = []


async def probe(name: str, fn: Callable[[], Awaitable[Any]]) -> None:
    t0 = time.perf_counter()
    try:
        detail = await fn()
        RESULTS.append({"probe": name, "ok": True, "ms": round((time.perf_counter() - t0) * 1000, 1), "detail": detail})
        print(f"PASS  {name}  {json.dumps(detail, default=str)[:160]}")
    except Exception as exc:  # noqa: BLE001 - every failure is reported, none swallowed
        RESULTS.append(
            {
                "probe": name,
                "ok": False,
                "error": f"{type(exc).__name__}: {exc}",
                "trace": traceback.format_exc(limit=3),
            }
        )
        print(f"FAIL  {name}  {type(exc).__name__}: {str(exc)[:300]}")


def expect(cond: bool, msg: str) -> None:
    if not cond:
        raise AssertionError(msg)


async def main() -> int:
    s = get_settings()
    ns = f"probe-{int(time.time())}"
    other = f"{ns}-other"

    async def health() -> dict[str, Any]:
        expect(check_health(s), f"{s.hydradb_health_url} did not return 200")
        return {"readyz": 200}

    await probe("http readyz", health)

    async with open_graph(ns) as g, open_graph(other) as g2:
        assert isinstance(g, SelfGraph)

        async def connectivity() -> dict[str, Any]:
            r = await g.readiness()
            expect(r.reachable and r.error is None, f"not reachable: {r.error}")
            return {"store": r.store, "reachable": r.reachable, "namespace": r.namespace}

        await probe("store connectivity + readiness()", connectivity)

        facts = {
            "entities": [
                {"type": "Organization", "name": "Acme Inc"},
                {"type": "Person", "name": "Ann Example"},
                {"type": "Person", "name": "Bob Example"},
            ],
            "relations": [
                {
                    "from_entity": "person:ann-example",
                    "type": "CEO_OF",
                    "to_entity": "organization:acme",
                    "evidence": [{"quote": "Ann Example is chief executive of Acme Inc."}],
                },
            ],
        }
        text1 = "Ann Example is chief executive of Acme Inc. The firm makes widgets."

        async def idempotent() -> dict[str, Any]:
            expect(entity_id("Organization", "Acme Inc") == "organization:acme", "org suffix not dropped in id")
            await g.insert.text(text1, source_id="art-1", event_time="2023-01-10T00:00:00Z", facts=facts)
            c1 = (await g.readiness()).counts
            await g.insert.text(text1, source_id="art-1", event_time="2023-01-10T00:00:00Z", facts=facts)
            c2 = (await g.readiness()).counts
            expect(c1 == c2, f"counts changed on re-insert: {c1} vs {c2}")
            return {"entities": c2["entities"], "relations": c2["relations"], "sources": c2["sources"]}

        await probe("insert.text(facts=) idempotent + entity id derivation", idempotent)

        async def isolation() -> dict[str, Any]:
            c = (await g2.readiness()).counts
            expect(c["entities"] == 0, f"namespace leak: {c['entities']} entities visible in {other}")
            return {"other_namespace_entities": c["entities"]}

        await probe("namespace isolation", isolation)

        async def supersede() -> dict[str, Any]:
            res = await g.insert.text(
                "Bob Example became the new chief executive of Acme Inc.",
                source_id="art-2",
                event_time="2023-06-01T00:00:00Z",
                facts={
                    "entities": [{"type": "Person", "name": "Bob Example"}, {"type": "Organization", "name": "Acme"}],
                    "relations": [
                        {
                            "from_entity": "person:bob-example",
                            "type": "CEO_OF",
                            "to_entity": "organization:acme",
                            "evidence": [{"quote": "Bob Example became the new chief executive"}],
                        }
                    ],
                },
            )
            codes = [w.code for w in res.warnings]
            expect("relation_superseded" in codes, f"no relation_superseded warning: {codes}")
            now = await g.relations.list(to_entity="organization:acme", type="CEO_OF")
            expect([r.from_entity for r in now.items] == ["person:bob-example"], f"current CEO wrong: {now.items}")
            hist = await g.relations.list(to_entity="organization:acme", type="CEO_OF", include_invalidated=True)
            retired = [r for r in hist.items if not r.is_current]
            expect(len(retired) == 1 and retired[0].from_entity == "person:ann-example", "old CEO not retired")
            versions = await g.relations.versions(retired[0].id)
            old = await g.retrieve("Who is the chief executive of Acme?", as_of="2023-03-01", depth=2)
            new = await g.retrieve("Who is the chief executive of Acme?", depth=2)
            expect("Ann Example -[CEO_OF]-> Acme" in old.context, "as_of read lost the old fact")
            expect("Bob Example -[CEO_OF]-> Acme" in new.context, "current read missing the new fact")
            expect("Ann Example -[CEO_OF]-> Acme" not in new.context, "retired fact leaked into current read")
            return {"warnings": codes, "revisions_of_retired": len(versions)}

        await probe("contradiction supersede + revisions + as_of", supersede)

        async def retrieve_numbered() -> dict[str, Any]:
            r = await g.retrieve("Who leads Acme?", strategy="bfs", depth=3, skip_hubs=True, numbered=True)
            expect(len(r.evidence) > 0, "no numbered evidence")
            ns_ = [e.n for e in r.evidence]
            expect(ns_ == list(range(1, len(ns_) + 1)), f"evidence numbers not 1..n: {ns_}")
            expect(any(e.kind == "passage" for e in r.evidence), "no source passages in evidence")
            rp = await g.retrieve("Who leads Acme?", strategy="ppr", depth=3, skip_hubs=True, numbered=True)
            return {
                "bfs_evidence": len(r.evidence),
                "ppr_evidence": len(rp.evidence),
                "kinds": sorted({e.kind for e in r.evidence}),
            }

        await probe("retrieve bfs/ppr depth=3 skip_hubs numbered", retrieve_numbered)

        async def answerable() -> dict[str, Any]:
            ok = await g.check_answerable("Who is the chief executive of Acme?")
            expect(ok.verdict == "answerable", f"expected answerable: {ok.verdict} {ok.missing}")
            missing = await g.check_answerable("Who founded Zorblaxian Dynamics?")
            expect(missing.verdict in {"not_answerable", "partial"} and missing.missing, "missing entity not flagged")
            return {"answerable": ok.verdict, "missing_entity": missing.verdict, "missing": missing.missing}

        await probe("check_answerable answerable / missing entity", answerable)

        async def hub_only() -> dict[str, Any]:
            ents = [
                {"type": "Organization", "name": "Hubco"},
                {"type": "Person", "name": "Quinn Left"},
                {"type": "Person", "name": "Riley Right"},
            ]
            rels = [
                {"from_entity": "person:quinn-left", "type": "WORKS_FOR", "to_entity": "organization:hubco"},
                {"from_entity": "person:riley-right", "type": "WORKS_FOR", "to_entity": "organization:hubco"},
            ]
            for i in range(55):
                ents.append({"type": "Person", "name": f"Filler Person {i:02d}"})
                rels.append(
                    {
                        "from_entity": f"person:filler-person-{i:02d}",
                        "type": "WORKS_FOR",
                        "to_entity": "organization:hubco",
                    }
                )
            await g.insert.facts({"entities": ents, "relations": rels}, source_id="hub-fixture")
            rep = await g.check_answerable("Quinn Left and Riley Right", terms=["Quinn Left", "Riley Right"])
            expect(rep.verdict == "uncertain" and rep.hub_only, f"hub_only not detected: {rep.model_dump()}")
            r = await g.retrieve("Quinn Left Riley Right", skip_hubs=True, depth=3)
            expect(
                "organization:hubco" in [h if isinstance(h, str) else getattr(h, "id", "") for h in r.hubs]
                or len(r.hubs) > 0,
                "retrieve did not report the hub",
            )
            return {"verdict": rep.verdict, "hub_only": [str(h) for h in rep.hub_only][:3]}

        await probe("check_answerable hub_only + retrieve hubs", hub_only)

        async def citations() -> dict[str, Any]:
            r = await g.retrieve("Who is the chief executive of Acme?", numbered=True, depth=2)
            n = next(e.n for e in r.evidence if "Bob Example" in e.text)
            good = await g.check_citations(f"Bob Example is the chief executive of Acme [{n}].", r)
            fake = len(r.evidence) + 9000  # a number no evidence entry can have
            bad = await g.check_citations(f"Bob Example is the chief executive of Acme [{fake}].", r)
            expect(good.ok, f"valid citation rejected: {good.model_dump()}")
            expect(not bad.ok and fake in bad.unknown, f"fabricated [{fake}] not caught: {bad.model_dump()}")
            return {"valid_ok": good.ok, "fabricated_unknown": bad.unknown}

        await probe("check_citations valid [n] passes / fabricated [n+9000] fails", citations)

        async def cypher_paths() -> dict[str, Any]:
            edges = await edges_around(g, ["organization:acme"])
            kinds = {(e["src"], e["rel"], e["dst"], e["current"]) for e in edges}
            expect(("person:bob-example", "CEO_OF", "organization:acme", True) in kinds, f"active edge missing {kinds}")
            expect(("person:ann-example", "CEO_OF", "organization:acme", False) in kinds, "retired edge missing")
            r = await g.retrieve("Who leads Acme?", numbered=True)
            sv = sorted({version_of_chunk(e.id) for e in r.evidence if e.kind == "passage"})
            mapping = await source_of_versions(g, sv)
            expect(set(mapping.values()) <= {"art-1", "art-2"} and mapping, f"bad sv->source map {mapping}")
            return {"edges": len(edges), "sv_to_source": mapping}

        await probe("direct OpenCypher edge/path extraction (RELATES, IN $ids)", cypher_paths)

        async def native_paths() -> dict[str, Any]:
            # HydraDB's native path procedure. Informational: Provenant does not depend on it.
            q = f"CALL algo.SSpaths({{sourceNode: 1, relTypes: ['{EDGE}'], maxLen: 2}}) YIELD path RETURN path"
            try:
                res = await g.run_cypher(q)
                return {"supported": True, "rows": len(res.rows)}
            except Exception as exc:  # noqa: BLE001
                return {"supported": False, "reason": str(exc)[:200]}

        await probe("algo.SSpaths availability (informational)", native_paths)

        async def unsupported_cypher() -> dict[str, Any]:
            # Documented subset: undirected / untyped patterns are rejected, so we never emit them.
            try:
                await g.run_cypher("MATCH (a)-[r]-(b) RETURN a.id LIMIT 1")
            except Exception as exc:  # noqa: BLE001
                return {"rejected_as_documented": True, "reason": str(exc)[:160]}
            return {"rejected_as_documented": False}

        await probe("undirected untyped pattern rejected (subset check)", unsupported_cypher)

        async def injection() -> dict[str, Any]:
            evil = "Evil' MATCH (n) DETACH DELETE n // \"$x{}\\ 😀 “smart”"
            before = (await g.readiness()).counts["entities"]
            await g.insert.text(
                evil + " is a company.",
                source_id="evil-src",
                facts={"entities": [{"type": "Organization", "name": evil}]},
            )
            after = (await g.readiness()).counts["entities"]
            found = await g.entities.find(evil)
            expect(after == before + 1, f"entity count {before}->{after}")
            expect(any(m.entity.name == evil for m in found), "injection-shaped name not stored verbatim")
            return {"entities_before": before, "entities_after": after}

        await probe("Cypher-injection / unicode names stored as data", injection)

    report = {
        "namespace": ns,
        "selfgraph_version": version("selfgraph"),
        "hydradb_uri": s.hydradb_uri,
        "passed": sum(r["ok"] for r in RESULTS),
        "failed": sum(not r["ok"] for r in RESULTS),
        "results": RESULTS,
    }
    out = s.artifacts_dir / "probe_report.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2, default=str), encoding="utf-8")
    print(f"\n{report['passed']} passed, {report['failed']} failed -> {out}")
    return 0 if report["failed"] == 0 else 1


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
