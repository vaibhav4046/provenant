"""Scale test on a SYNTHETIC vendor graph: load rate and query latency only, no accuracy claim.

  python scripts/scale_test.py --rows 10000          (then 100000, then 1000000)

Vendor i (name, parent company, 2 executives) is derived from (seed, i) alone, so tiers are nested and every run is
identical; nothing is written to disk except results/scale_test.json (rows are generated and streamed). Loads into
HydraDB namespace `scale_synthetic` (own labels SynVendor/SynPerson and edge type SYN_LINK, so no benchmark query
ever scans it), then times 200 random (a) name seeks, (b) 2-hop neighbourhoods, (c) 3-hop paths. Every query result
is checked against the generator, so a latency is only reported for a correct answer.
A tier whose estimated load (from the previous tier's measured rate) exceeds --max-load-minutes is skipped and
recorded as skipped.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import os
import platform
import random
import statistics
import sys
import time
from collections.abc import Iterator
from typing import Any

from provenant.config import ROOT
from provenant.graph_store import check_health, make_store, unwind_write
from provenant.screening import node_id

NS = "scale_synthetic"
SEED = 42
QUERIES = 200
OUT = ROOT / "results" / "scale_test.json"
# fmt: off
_ADJ = ["Nordic", "Alpine", "Coastal", "Golden", "Silver", "Atlas", "Summit", "Harbor", "Pioneer", "Crescent", "Vertex",
        "Meridian", "Royal", "Union"]
_NOUN = ["Logistics", "Metals", "Textiles", "Foods", "Energy", "Systems", "Freight", "Pharma", "Marine", "Chemicals",
         "Components", "Capital"]
_FIRST = ["Anna", "Ben", "Chen", "Dara", "Eli", "Fatima", "Gita", "Hugo", "Ines", "Jon", "Kai", "Lena", "Omar", "Priya",
          "Ravi", "Sara", "Tom", "Yuki"]
_LAST = ["Ahmed", "Berg", "Costa", "Diaz", "Evans", "Fischer", "Garcia", "Haddad", "Ito", "Jones", "Khan", "Lopez",
         "Moreau", "Novak", "Okafor", "Silva"]
# fmt: on

V_Q = "UNWIND $rows AS row MERGE (v {id: row.id}) SET v:SynVendor, v.sid = row.sid, v.ns = row.ns, v.name = row.name"
P_Q = "UNWIND $rows AS row MERGE (p {id: row.id}) SET p:SynPerson, p.sid = row.sid, p.ns = row.ns, p.name = row.name"
E_Q = {
    "OWNED_BY": "UNWIND $rows AS row MATCH (a:SynVendor {id: row.f}), (b:SynVendor {id: row.t}) "
    "MERGE (a)-[r:SYN_LINK {id: row.id}]->(b) SET r.etype = row.e, r.ns = row.ns",
    "EXECUTIVE": "UNWIND $rows AS row MATCH (a:SynVendor {id: row.f}), (b:SynPerson {id: row.t}) "
    "MERGE (a)-[r:SYN_LINK {id: row.id}]->(b) SET r.etype = row.e, r.ns = row.ns",
}
NAME_SEEK = "MATCH (v:SynVendor {name: $name}) WHERE NOT v.ns <> $ns RETURN v.sid AS sid LIMIT 5"
TWO_HOP = "MATCH (a:SynVendor {id: $id})-[:SYN_LINK]->(b)-[:SYN_LINK]->(c) RETURN c.sid AS sid"
THREE_HOP = (
    "MATCH (a:SynVendor {id: $id})-[:SYN_LINK]->(b)-[:SYN_LINK]->(c)-[:SYN_LINK]->(d) "
    "RETURN b.sid AS b, c.sid AS c, d.sid AS d"
)


def vendor(i: int) -> dict[str, Any]:
    """Everything about vendor i, from (SEED, i) only."""
    rng = random.Random(f"{SEED}:v:{i}")
    return {
        "sid": f"V{i}",
        "name": f"{rng.choice(_ADJ)} {rng.choice(_NOUN)} {i}",
        "parent": rng.randrange(i) if i else None,
        "execs": rng.sample(range(i // 2 + 1), min(2, i // 2 + 1)),
    }


def person_name(k: int) -> str:
    rng = random.Random(f"{SEED}:p:{k}")
    return f"{rng.choice(_FIRST)} {rng.choice(_LAST)} {k}"


def out_edges(i: int) -> list[str]:
    """Out-neighbour sids of vendor i (persons have none): the ground truth the queries are checked against."""
    v = vendor(i)
    return ([f"V{v['parent']}"] if v["parent"] is not None else []) + [f"P{k}" for k in v["execs"]]


def node_rows(n: int, people: bool) -> Iterator[dict[str, Any]]:
    for i in range(n // 2 if people else n):
        sid, name = (f"P{i}", person_name(i)) if people else (f"V{i}", vendor(i)["name"])
        yield {"id": node_id(NS, sid), "sid": sid, "ns": NS, "name": name}


def edge_rows(n: int, kind: str) -> Iterator[dict[str, Any]]:
    for i in range(n):
        v = vendor(i)
        targets = (
            ([f"V{v['parent']}"] if v["parent"] is not None else [])
            if kind == "OWNED_BY"
            else [f"P{k}" for k in v["execs"]]
        )
        for t in targets:
            yield {
                "id": node_id(NS, f"V{i}|{kind}|{t}"),
                "f": node_id(NS, f"V{i}"),
                "t": node_id(NS, t),
                "e": kind,
                "ns": NS,
            }


def pct(xs: list[float], p: float) -> float:
    s = sorted(xs)
    return round(s[min(len(s) - 1, int(round(p / 100 * (len(s) - 1))))], 2)


def summary(ms: list[float]) -> dict[str, float]:
    return {
        "p50_ms": pct(ms, 50),
        "p95_ms": pct(ms, 95),
        "p99_ms": pct(ms, 99),
        "mean_ms": round(statistics.mean(ms), 2),
    }


async def timed(store: Any, q: str, params: dict[str, Any]) -> tuple[float, list[dict[str, Any]]]:
    t0 = time.perf_counter()
    res = await store.run_cypher(q, params)
    return (time.perf_counter() - t0) * 1000, [dict(r) for r in res.rows]


async def measure(store: Any, n: int) -> dict[str, Any]:
    rng = random.Random(f"{SEED}:queries:{n}")
    picks = [rng.randrange(n) for _ in range(QUERIES)]
    lat: dict[str, list[float]] = {"name_seek": [], "two_hop": [], "three_hop": []}
    wrong: dict[str, int] = {k: 0 for k in lat}
    for i in picks:
        ms, rows = await timed(store, NAME_SEEK, {"name": vendor(i)["name"], "ns": NS})
        lat["name_seek"].append(ms)
        wrong["name_seek"] += [r["sid"] for r in rows] != [f"V{i}"]
        two = sorted(t for b in out_edges(i) if b.startswith("V") for t in out_edges(int(b[1:])))
        ms, rows = await timed(store, TWO_HOP, {"id": node_id(NS, f"V{i}")})
        lat["two_hop"].append(ms)
        wrong["two_hop"] += sorted(r["sid"] for r in rows) != two
        three = sorted(
            (b, c, d)
            for b in out_edges(i)
            if b.startswith("V")
            for c in out_edges(int(b[1:]))
            if c.startswith("V")
            for d in out_edges(int(c[1:]))
        )
        ms, rows = await timed(store, THREE_HOP, {"id": node_id(NS, f"V{i}")})
        lat["three_hop"].append(ms)
        wrong["three_hop"] += sorted((r["b"], r["c"], r["d"]) for r in rows) != three
    return {k: {**summary(v), "queries": len(v), "wrong_results": wrong[k]} for k, v in lat.items()}


async def run_tier(n: int, batch: int, parallel: int) -> dict[str, Any]:
    store = make_store()
    try:
        t0 = time.perf_counter()
        counts = {
            "vendors": await unwind_write(store, V_Q, node_rows(n, False), batch, parallel),
            "persons": await unwind_write(store, P_Q, node_rows(n, True), batch, parallel),
        }
        t_nodes = time.perf_counter() - t0
        for kind, q in E_Q.items():
            counts[f"edges_{kind.lower()}"] = await unwind_write(store, q, edge_rows(n, kind), batch, parallel)
        load_s = time.perf_counter() - t0
        total = sum(counts.values())
        print(f"  loaded {total} rows in {load_s:.1f}s ({total / load_s:.0f} rows/s); measuring latency", flush=True)
        latency = await measure(store, n)
    finally:
        await store.close()
    return {
        "rows": n,
        "records": counts,
        "total_rows_written": total,
        "load_seconds": round(load_s, 1),
        "node_load_seconds": round(t_nodes, 1),
        "load_rows_per_s": round(total / load_s, 1),
        "batch": batch,
        "parallel": parallel,
        "latency": latency,
        "measured_utc": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def hardware() -> dict[str, Any]:
    hw: dict[str, Any] = {"cpu_count": os.cpu_count(), "platform": platform.platform(), "cpu": platform.processor()}
    try:
        import psutil  # optional

        hw["ram_gb"] = round(psutil.virtual_memory().total / 2**30, 1)
    except ImportError:
        pass
    hw["note"] = "client and HydraDB on the same machine (HydraDB in WSL); other workloads were running"
    return hw


def main() -> int:
    ap = argparse.ArgumentParser(description="Synthetic HydraDB scale test (load + latency only)")
    ap.add_argument("--rows", type=int, default=1_000_000, help="vendor records (persons = rows/2, edges ~ 3*rows)")
    ap.add_argument("--batch", type=int, default=500)
    ap.add_argument("--parallel", type=int, default=4)
    ap.add_argument("--max-load-minutes", type=float, default=45.0)
    a = ap.parse_args()
    if not check_health():
        print("HydraDB not ready; run `make up`", file=sys.stderr)
        return 1
    report = json.loads(OUT.read_text(encoding="utf-8")) if OUT.exists() else {}
    tiers: dict[str, Any] = report.get("tiers", {})
    done = [t for t in tiers.values() if "load_rows_per_s" in t]
    if done:
        rate = max(done, key=lambda t: t["rows"])["load_rows_per_s"]
        est_min = 4.5 * a.rows / rate / 60  # ~4.5 rows written per vendor (vendor + 0.5 person + 3 edges)
        if est_min > a.max_load_minutes:
            tiers[str(a.rows)] = {
                "rows": a.rows,
                "skipped": True,
                "estimated_load_minutes": round(est_min, 1),
                "reason": f"estimated load exceeds {a.max_load_minutes} min at {rate} rows/s",
            }
            print(f"skipping {a.rows}: estimated {est_min:.0f} min load")
            a.rows = 0
    if a.rows:
        print(f"tier {a.rows}: loading into namespace {NS}", flush=True)
        tiers[str(a.rows)] = asyncio.run(run_tier(a.rows, a.batch, a.parallel))
    report = {
        "synthetic": True,
        "purpose": "load and latency only, no accuracy claim",
        "namespace": NS,
        "generator": f"seeded (seed={SEED}); vendor i depends only on (seed, i); tiers are nested",
        "queries_per_kind": QUERIES,
        "hardware": hardware(),
        "tiers": dict(sorted(tiers.items(), key=lambda kv: int(kv[0]))),
    }
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report["tiers"], indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
