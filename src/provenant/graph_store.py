"""HydraDB connection + the few raw OpenCypher reads Provenant needs.

SelfGraph does the heavy lifting (retrieve / check_answerable / check_citations all
execute their walks as queries against HydraDB). This module adds:
  * connection with explicit timeouts and a readiness gate,
  * `edges_around`: typed edges (with event_time and is_current) for the UI path view,
  * `source_of_versions`: map passage ids (sv:<hash>:chunk:n) back to article source ids.

Every query here uses only the HydraDB OpenCypher subset verified by scripts/probe_hydradb.py:
one directed relationship type (`RELATES`), property projections, `IN` with list parameters.
All values travel as parameters, never string-formatted into Cypher (no injection surface).
"""

from __future__ import annotations

import asyncio
import re
from collections.abc import AsyncIterator, Iterable
from contextlib import asynccontextmanager
from typing import Any

import httpx
from selfgraph import HydraDBStore, Schema, SelfGraph
from selfgraph._serde import L_ENTITY
from selfgraph.retrieval import _short_tokens, _stems, _tokens

from .config import Settings, get_settings
from .schema import build_schema

EDGE = "RELATES"  # SelfGraph keeps every relation under one HydraDB edge type and filters on r.etype


class HydraDBUnavailableError(RuntimeError):
    """HydraDB is not reachable / not ready. Callers degrade gracefully instead of crashing."""


def check_health(settings: Settings | None = None, timeout_s: float = 2.0) -> bool:
    s = settings or get_settings()
    try:
        return httpx.get(s.hydradb_health_url, timeout=timeout_s).status_code == 200
    except httpx.HTTPError:
        return False


_SEEK_PAGE = 1000
_SEEK_CONCURRENCY = 16
_EDGE_CACHE_MAX = 200_000  # entity edge lists kept between writes
_WRITE_CYPHER = re.compile(r"\b(CREATE|MERGE|SET|DELETE|REMOVE|DETACH)\b", re.I)

# Name-word index for seed lookup, stored in HydraDB next to the graph (see SeekingHydraDBStore.seed_candidates).
NAME_TOKEN_LABEL = "PGNameToken"
NAME_INDEX_META_LABEL = "PGNameIndexMeta"
_NAME_INDEX_META_ID = "name-index"
# As SelfGraph's own name lookup on Postgres-backed HydraDB: at most this many entities per query word.
SEED_LIMIT_PER_TERM = 200


def name_terms(name: str, aliases: list[str] | tuple[str, ...] = ()) -> set[str]:
    """Index terms of an entity name, tokenised exactly as SelfGraph tokenises questions (plus singular stems)."""
    terms: set[str] = set()
    for text in (name, *aliases):
        toks = _tokens(text)
        terms |= toks | _stems(toks) | _short_tokens(text)
    return {t for t in terms if t}


class SeekingHydraDBStore(HydraDBStore):
    """HydraDBStore whose `property IN $list` node lookups run as one index seek per value.

    HydraDB (0.5.0) plans `n.prop = $v` as a property-index seek but `n.prop IN $list` as a full label scan.
    SelfGraph reads evidence with `target_id IN $batch`, which took ~16 s per batch on the MultiHop-RAG graph;
    the same lookup as parallel equality seeks takes well under a second and returns the same rows.
    The work still runs inside HydraDB (index seeks); results are merged in the order and page the base query
    defines (ORDER BY stored id, SKIP, LIMIT). Every other lookup shape goes to the base implementation.
    """

    name_index_ready: bool = False

    def __init__(self, *a: Any, **k: Any) -> None:
        super().__init__(*a, **k)
        self._edge_cache: dict[tuple, list[dict]] = {}

    async def _write(self, *a: Any, **k: Any) -> Any:
        self._edge_cache.clear()  # any write may change an edge list
        return await super()._write(*a, **k)

    async def _run(self, query: str, *a: Any, **k: Any) -> Any:
        if _WRITE_CYPHER.search(query):  # some SelfGraph writes (deletes, merges) go through _run
            self._edge_cache.clear()
        return await super()._run(query, *a, **k)

    @property
    def seed_candidates(self) -> Any:
        """SelfGraph reads seeds through this when present; exposed only once the namespace's name index exists.

        Without it SelfGraph ranks every entity (and check_answerable reads every entity and relation) per
        question, which is a full scan of the graph each time.
        """
        return self._seed_candidates if self.name_index_ready else None

    async def _seed_candidates(self, ns: str, terms: Any) -> list[dict]:
        """Entities whose name holds a query word: one index seek per word, then the entities by id."""
        words = sorted({t for term in terms for t in (term, *_stems([term])) if t})
        if not words:
            return []
        gate = asyncio.Semaphore(_SEEK_CONCURRENCY)

        async def seek(word: str) -> list[str]:
            async with gate:
                rows = await HydraDBStore.match_nodes(
                    self, ns, NAME_TOKEN_LABEL, equals={"token": word}, limit=SEED_LIMIT_PER_TERM
                )
            return [str(r["eid"]) for r in rows]

        ids = sorted({eid for part in await asyncio.gather(*(seek(w) for w in words)) for eid in part})
        if not ids:
            return []
        return await HydraDBStore.match_nodes(self, ns, L_ENTITY, any_of={"id": ids}, limit=len(ids))

    async def match_nodes(
        self,
        ns: str,
        label: str,
        *,
        equals: dict | None = None,
        any_of: dict | None = None,
        order_by: str = "id",
        skip: int = 0,
        limit: int = 1000,
        id_gt: str | None = None,
    ) -> list[dict]:
        lists = dict(any_of or {})
        if order_by != "id" or id_gt is not None or len(lists) != 1 or "id" in lists or set(lists) & set(equals or {}):
            return await super().match_nodes(
                ns, label, equals=equals, any_of=any_of, order_by=order_by, skip=skip, limit=limit, id_gt=id_gt
            )
        ((key, values),) = lists.items()
        gate = asyncio.Semaphore(_SEEK_CONCURRENCY)

        shape = repr(sorted((equals or {}).items()))

        async def seek(value: Any) -> list[dict]:
            ck = ("node", ns, label, key, repr(value), shape)
            if (hit := self._edge_cache.get(ck)) is not None:
                return hit
            out: list[dict] = []
            async with gate:
                while True:
                    page = await HydraDBStore.match_nodes(
                        self, ns, label, equals={**(equals or {}), key: value}, skip=len(out), limit=_SEEK_PAGE
                    )
                    out.extend(page)
                    if len(page) < _SEEK_PAGE:
                        if len(self._edge_cache) >= _EDGE_CACHE_MAX:
                            self._edge_cache.clear()
                        self._edge_cache[ck] = out  # same lifetime as edge lists: cleared by any write
                        return out

        parts = await asyncio.gather(*(seek(v) for v in dict.fromkeys(values)))
        merged = sorted((d for part in parts for d in part), key=lambda d: str(d["id"]))
        return merged[skip : skip + limit]

    async def match_edges(self, ns: str, *, from_label: str, **kw: Any) -> list[dict]:
        """An unanchored edge read from a label with no nodes in the namespace is empty: skip the edge scan.

        check_answerable lists preference edges (from Profile nodes) on every call; HydraDB answers that pattern
        by scanning all relationships, which exceeded the 30 s query limit on the MultiHop-RAG graph even though
        Provenant stores no profiles. The emptiness probe is a one-row index walk of the label.
        """
        anchored = any(kw.get(k) is not None for k in ("from_id", "to_id", "from_in", "to_in"))
        if not anchored and not await HydraDBStore.match_nodes(self, ns, from_label, limit=1):
            return []
        side = next((k for k in ("from_in", "to_in") if kw.get(k) is not None), None)
        if (
            side is None
            or kw.get("from_id") is not None
            or kw.get("to_id") is not None
            or (kw.get("from_in") is not None and kw.get("to_in") is not None)
        ):
            return await super().match_edges(ns, from_label=from_label, **kw)
        return await self._edges_by_seek(ns, from_label, side, kw)

    async def _edges_by_seek(self, ns: str, from_label: str, side: str, kw: dict[str, Any]) -> list[dict]:
        """`a.id IN $list` edge reads as one anchored seek per id, merged in the base query's order.

        Measured on HydraDB 0.5.0: one anchored seek takes ~4 ms, an `IN $list` call ~0.4 s, and both return the
        same rows in the same order (40/40 sampled calls). A depth-2 check_answerable reads ~12,000 entity edge lists,
        mostly the same hub entities question after question, so complete per-entity lists are cached until the
        next write (the graph does not change between writes; any write clears the cache).
        """
        ids = list(dict.fromkeys(kw[side]))
        skip, limit = int(kw.get("skip") or 0), int(kw.get("limit") or 1000)
        one = "from_id" if side == "from_in" else "to_id"
        base = {k: v for k, v in kw.items() if k not in ("from_in", "to_in", "from_id", "to_id", "skip", "limit")}
        gate = asyncio.Semaphore(_SEEK_CONCURRENCY)

        shape = repr(sorted(base.items()))

        async def seek(eid: str) -> list[dict]:
            ck = (ns, from_label, one, eid, shape)
            if (hit := self._edge_cache.get(ck)) is not None:
                return hit
            out: list[dict] = []
            complete = False
            async with gate:
                while len(out) < skip + limit:
                    page = await HydraDBStore.match_edges(
                        self, ns, from_label=from_label, **base, **{one: eid}, skip=len(out), limit=_SEEK_PAGE
                    )
                    out.extend(page)
                    if len(page) < _SEEK_PAGE:
                        complete = True
                        break
            if complete:  # only a whole edge list is reusable for another skip/limit
                if len(self._edge_cache) >= _EDGE_CACHE_MAX:
                    self._edge_cache.clear()  # ponytail: wholesale reset, LRU if hit rate ever matters
                self._edge_cache[ck] = out
            return out

        ob = "id" if kw.get("order_by", "id") == "id" else kw["order_by"]

        def key(e: dict) -> tuple[str, ...]:
            pr = e.get("props") or {}
            rev = pr.get("revision")
            return (
                str(pr.get(ob, "")),
                f"{rev:020d}" if isinstance(rev, int) else str(rev or ""),
                str(e.get("from_id")),
                str(e.get("to_id")),
                str(e.get("type")),
            )

        merged = sorted((e for part in await asyncio.gather(*(seek(i) for i in ids)) for e in part), key=key)
        return merged[skip : skip + limit]


def make_store(settings: Settings | None = None) -> HydraDBStore:
    s = settings or get_settings()
    return SeekingHydraDBStore(
        s.hydradb_uri,
        auth=("neo4j", s.hydradb_token()),
        connection_timeout=s.hydradb_connect_timeout_s,
        max_transaction_retry_time=s.hydradb_query_timeout_s,
        # one question fans out into many seeks: wait for a pooled connection instead of failing after 10 s
        connection_acquisition_timeout=60.0,
        max_connection_pool_size=128,
    )


async def unwind_write(
    store: HydraDBStore, query: str, rows: Iterable[dict[str, Any]], batch: int = 1000, parallel: int = 8
) -> int:
    """Bulk write: `query` runs once per batch as `UNWIND $rows AS row ...`, up to `parallel` batches in flight.

    Rows are streamed (at most ~2*parallel batches held in memory). Returns the number of rows written.
    """
    pending: set[asyncio.Task[Any]] = set()
    n = 0

    async def drain(until: int) -> None:
        while len(pending) > until:
            done, _ = await asyncio.wait(pending, return_when=asyncio.FIRST_COMPLETED)
            for t in done:
                pending.discard(t)
                t.result()  # re-raise the first failed batch

    chunk: list[dict[str, Any]] = []
    for row in rows:
        chunk.append(row)
        n += 1
        if len(chunk) >= batch:
            pending.add(asyncio.create_task(store.run_cypher(query, {"rows": chunk})))
            chunk = []
            await drain(parallel - 1)
    if chunk:
        pending.add(asyncio.create_task(store.run_cypher(query, {"rows": chunk})))
    await drain(0)
    return n


async def name_index_exists(store: HydraDBStore, ns: str) -> bool:
    return bool(await HydraDBStore.match_nodes(store, ns, NAME_INDEX_META_LABEL, limit=1))


async def drop_name_index_marker(store: Any, ns: str) -> None:
    """Called before writing to a namespace: an index that may miss new entities must not be used."""
    if not isinstance(store, HydraDBStore):
        return
    if await name_index_exists(store, ns):
        await store.delete_node(ns, NAME_INDEX_META_LABEL, _NAME_INDEX_META_ID)
    if isinstance(store, SeekingHydraDBStore):
        store.name_index_ready = False


async def build_name_index(graph: SelfGraph, batch: int = 2000) -> dict[str, int]:
    """(Re)build the name-word index of every stored entity, then write the namespace's ready marker.

    Entities are read once, in id-ordered pages, from HydraDB; rows are written back to HydraDB. Stale rows of
    deleted or renamed entities only add candidates (they are resolved by id, and missing ids drop out).
    """
    store, ns = graph.store, graph.namespace
    if not isinstance(store, HydraDBStore):
        raise TypeError("the name index is a HydraDB feature")
    await drop_name_index_marker(store, ns)
    rows: list[tuple[str, dict]] = []
    entities = written = 0
    after: str | None = None
    while True:
        page = await HydraDBStore.match_nodes(store, ns, L_ENTITY, limit=1000, id_gt=after)
        if not page:
            break
        for props in page:
            entities += 1
            eid = str(props["id"])
            for term in sorted(name_terms(str(props.get("name") or ""), list(props.get("aliases") or []))):
                rid = f"tok:{term}:{eid}"
                rows.append((rid, {"id": rid, "token": term, "eid": eid}))
        after = str(page[-1]["id"])
        while len(rows) >= batch:
            await store.upsert_nodes(ns, NAME_TOKEN_LABEL, rows[:batch])
            written += batch
            rows = rows[batch:]
    if rows:
        await store.upsert_nodes(ns, NAME_TOKEN_LABEL, rows)
        written += len(rows)
    await store.upsert_nodes(
        ns, NAME_INDEX_META_LABEL, [(_NAME_INDEX_META_ID, {"id": _NAME_INDEX_META_ID, "entities": entities})]
    )
    if isinstance(store, SeekingHydraDBStore):
        store.name_index_ready = True
    return {"entities": entities, "token_rows": written}


@asynccontextmanager
async def open_graph(
    namespace: str | None = None,
    *,
    settings: Settings | None = None,
    schema: Schema | None = None,
    require_ready: bool = True,
) -> AsyncIterator[SelfGraph]:
    """SelfGraph on HydraDB with our ontology, supersede-on-contradiction and default resolution."""
    s = settings or get_settings()
    if require_ready and not check_health(s):
        raise HydraDBUnavailableError(f"HydraDB not ready at {s.hydradb_health_url}; run `make up`")
    graph = SelfGraph(
        make_store(s),
        namespace=namespace or s.hydradb_namespace,
        schema=schema or build_schema(),
        schema_mode="warn",
        contradiction="supersede",
        resolver="default",
        extraction="regex",  # never used for ingestion: we always pass facts explicitly
        seeds="synonyms",
    )
    async with graph:
        store = graph.store
        if isinstance(store, SeekingHydraDBStore):
            store.name_index_ready = await name_index_exists(store, graph.namespace)
        yield graph


async def edges_around(graph: SelfGraph, entity_ids: list[str], limit: int = 400) -> list[dict[str, Any]]:
    """Typed edges touching the given entities, current and retired, executed in HydraDB."""
    if not entity_ids:
        return []
    ns = graph.namespace
    cols = (
        "r.fa AS src, r.etype AS rel, r.tb AS dst, r.is_current AS current, r.event_time AS event_time, "
        "r.revision AS revision, r.sid AS rid"
    )
    out: list[dict[str, Any]] = []
    seen: set[tuple[Any, ...]] = set()
    for side in ("fa", "tb"):
        q = f"MATCH (a)-[r:{EDGE}]->(b) WHERE r.ns = $ns AND r.{side} IN $ids RETURN {cols} LIMIT $limit"
        params: dict[str, Any] = {"ns": ns, "ids": entity_ids, "limit": limit}
        res = await graph.run_cypher(q, params)
        for row in res.rows:
            if row.get("rel") in {"HAS_VERSION", "HAS_CHUNK", "EVIDENCE", "MENTIONED_IN"} or row.get("rid") is None:
                continue
            if not str(row.get("rid", "")).startswith("relation:"):
                continue
            key = (row["rid"], row.get("revision"))
            if key in seen:
                continue
            seen.add(key)
            out.append(dict(row))
    out.sort(key=lambda r: (str(r.get("event_time") or ""), str(r["rid"]), int(r.get("revision") or 0)))
    return out


async def source_of_versions(graph: SelfGraph, version_ids: list[str]) -> dict[str, str]:
    """{'sv:<hash>': '<source_id>'} using the HAS_VERSION edges SelfGraph writes in HydraDB."""
    if not version_ids:
        return {}
    q = (
        f"MATCH (a)-[r:{EDGE}]->(b) WHERE r.ns = $ns AND r.etype = 'HAS_VERSION' AND r.tb IN $ids "
        "RETURN r.fa AS source, r.tb AS version"
    )
    params: dict[str, Any] = {"ns": graph.namespace, "ids": sorted(set(version_ids))}
    res = await graph.run_cypher(q, params)
    return {row["version"]: str(row["source"]).removeprefix("source:") for row in res.rows}


def version_of_chunk(chunk_id: str) -> str:
    """'sv:abc:chunk:3' -> 'sv:abc'."""
    return chunk_id.split(":chunk:")[0]
