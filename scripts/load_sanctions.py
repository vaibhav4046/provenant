"""Bulk-load OpenSanctions targets.simple.csv into HydraDB namespace `sanctions` (never `proofgraph`).

  python scripts/load_sanctions.py [--csv data/opensanctions/targets.simple.csv] [--batch 500] [--parallel 8]

One SanctionEntity node per row plus one SanctionToken row per distinct name/alias word (the screening seek index),
written with batched `UNWIND ... MERGE` (idempotent: re-running updates in place). The CSV is untrusted data: it is
parsed with the csv module only and every value travels as a Cypher parameter. Writes
artifacts/sanctions_load_report.json.
"""

from __future__ import annotations

import argparse
import asyncio
import csv
import json
import sys
import time
from collections.abc import Iterator
from itertools import islice
from pathlib import Path

from selfgraph import HydraDBStore

from provenant.config import ROOT
from provenant.graph_store import check_health, make_store, unwind_write
from provenant.screening import (
    ENTITY_LABEL,
    META_LABEL,
    SANCTIONS_NS,
    TOKEN_LABEL,
    node_id,
    split_list,
    tokens,
)

NS = SANCTIONS_NS
assert NS != "proofgraph"
MAX_FIELD = 4000  # keeps one row well under HydraDB's 2 MB message cap
ENTITY_Q = (
    f"UNWIND $rows AS row MERGE (n {{id: row.id}}) SET n:{ENTITY_LABEL}, n.sid = row.sid, n.ns = row.ns, "
    "n.schema = row.schema, n.name = row.name, n.aliases = row.aliases, n.countries = row.countries, "
    "n.programs = row.programs, n.datasets = row.datasets, n.first_seen = row.first_seen, n.last_seen = row.last_seen"
)
TOKEN_Q = (
    f"UNWIND $rows AS row MERGE (t {{id: row.id}}) "
    f"SET t:{TOKEN_LABEL}, t.token = row.token, t.eid = row.eid, t.ns = row.ns"
)


def rows(path: Path) -> Iterator[tuple[dict, list[dict]]]:
    csv.field_size_limit(10_000_000)
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            sid = (r.get("id") or "").strip()
            name = (r.get("name") or "").strip()
            if not sid or not name:
                continue
            eid = node_id(NS, sid)
            ent = {
                "id": eid,
                "sid": sid,
                "ns": NS,
                "schema": r.get("schema") or "",
                "name": name[:MAX_FIELD],
                "aliases": (r.get("aliases") or "")[:MAX_FIELD],
                "countries": r.get("countries") or "",
                "programs": (r.get("program_ids") or "")[:MAX_FIELD],
                "datasets": (r.get("dataset") or "")[:MAX_FIELD],
                "first_seen": r.get("first_seen") or "",
                "last_seen": r.get("last_seen") or "",
            }
            words = set(tokens(name)).union(*(tokens(a) for a in split_list(r.get("aliases") or "")))
            toks = [{"id": node_id(NS, f"tok:{w}:{sid}"), "token": w, "eid": eid, "ns": NS} for w in sorted(words)]
            yield ent, toks


async def count_stored(store: HydraDBStore, ids: list[int]) -> int:
    """Entities actually in HydraDB, counted by id seeks (a label-wide count(*) exceeds the 30 s query limit)."""
    gate = asyncio.Semaphore(8)

    async def one(chunk: list[int]) -> int:
        async with gate:
            res = await store.run_cypher(
                f"MATCH (n:{ENTITY_LABEL}) WHERE n.id IN $ids AND NOT n.ns <> $ns RETURN count(*) AS n",
                {"ids": chunk, "ns": NS},
            )
            return int(res.rows[0]["n"])

    uniq = sorted(set(ids))
    return sum(await asyncio.gather(*(one(uniq[i : i + 256]) for i in range(0, len(uniq), 256))))


async def load(path: Path, batch: int, parallel: int, limit: int | None) -> dict:
    def parsed() -> Iterator[tuple[dict, list[dict]]]:
        return islice(rows(path), limit)

    store = make_store()
    t0 = time.perf_counter()
    try:
        n_ent = await unwind_write(store, ENTITY_Q, (e for e, _ in parsed()), batch, parallel)
        print(f"  {n_ent} entities in {time.perf_counter() - t0:.0f}s", flush=True)
        n_tok = await unwind_write(store, TOKEN_Q, (t for _, ts in parsed() for t in ts), batch * 2, parallel)
        print(f"  {n_tok} name-token rows in {time.perf_counter() - t0:.0f}s total", flush=True)
        load_s = time.perf_counter() - t0
        stored = await count_stored(store, [e["id"] for e, _ in parsed()])
        await store.run_cypher(
            f"UNWIND $rows AS row MERGE (m {{id: row.id}}) SET m:{META_LABEL}, m.ns = row.ns, m.entities = row.n, "
            "m.loaded_at = row.at",
            {"rows": [{"id": node_id(NS, "meta"), "ns": NS, "n": stored, "at": time.strftime("%Y-%m-%dT%H:%M:%SZ")}]},
        )
    finally:
        await store.close()
    return {
        "namespace": NS,
        "source": str(path.relative_to(ROOT)) if path.is_relative_to(ROOT) else str(path),
        "licence": "OpenSanctions, CC BY-NC 4.0 (non-commercial)",
        "csv_rows_loaded": n_ent,
        "token_rows": n_tok,
        "entities_in_hydradb": stored,
        "load_seconds": round(load_s, 1),
        "rows_per_s": round((n_ent + n_tok) / load_s, 1),
        "entities_per_s": round(n_ent / load_s, 1),
        "batch": batch,
        "parallel": parallel,
    }


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--csv", type=Path, default=ROOT / "data" / "opensanctions" / "targets.simple.csv")
    ap.add_argument("--batch", type=int, default=500)
    ap.add_argument("--parallel", type=int, default=8)
    ap.add_argument("--limit", type=int, default=None, help="load only the first N rows (smoke test)")
    a = ap.parse_args()
    if not check_health():
        print("HydraDB not ready; run `make up`", file=sys.stderr)
        return 1
    rep = asyncio.run(load(a.csv, a.batch, a.parallel, a.limit))
    out = ROOT / "artifacts" / "sanctions_load_report.json"
    out.write_text(json.dumps(rep, indent=2), encoding="utf-8")
    print(json.dumps(rep, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
