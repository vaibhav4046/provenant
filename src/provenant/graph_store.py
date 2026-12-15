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
import heapq
import itertools
import operator
import os
import re
from collections.abc import AsyncIterator, Callable, Iterable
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
_SEEK_CONCURRENCY = 48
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


def _perf_on(name: str) -> bool:
    return os.environ.get(name, "1") != "0"


def _edge_sort_key(ob: str) -> Callable[[dict], tuple[str, ...]]:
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

    return key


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
        self._epoch: int = 0
        self._edge_cache: dict[tuple, list[Any]] = {}
        self._node_cache: dict[tuple, dict | None] = {}
        self._token_cache: dict[tuple, list[str]] = {}
        self._nonempty_labels: dict[tuple[str, str], bool] = {}
        self._adj_cache: dict[tuple[str, int, str], list[Any]] = {}
        self._chunk_cache: dict[tuple[str, int, str], list[tuple[str, str, str]]] = {}
        self._seek_gate = asyncio.Semaphore(_SEEK_CONCURRENCY)
        self._clear_hooks: list[Callable[[], None]] = []

    @property
    def epoch(self) -> int:
        return self._epoch

    def _clear_caches(self) -> None:
        self._epoch += 1
        self._edge_cache.clear()
        self._node_cache.clear()
        self._token_cache.clear()
        self._nonempty_labels.clear()
        self._adj_cache.clear()
        self._chunk_cache.clear()
        for hook in self._clear_hooks:
            hook()

    async def _write(self, *a: Any, **k: Any) -> Any:
        self._clear_caches()  # any write may change nodes or edge lists
        return await super()._write(*a, **k)

    async def _run(self, query: str, *a: Any, **k: Any) -> Any:
        if _WRITE_CYPHER.search(query):  # some SelfGraph writes (deletes, merges) go through _run
            self._clear_caches()
        return await super()._run(query, *a, **k)

    async def _label_exists(self, ns: str, label: str) -> bool:
        if not _perf_on("PROVENANT_PERF_EMPTY_LABELS"):
            return True
        ck = (ns, label)
        if (hit := self._nonempty_labels.get(ck)) is not None:
            return hit
        exists = bool(await HydraDBStore.match_nodes(self, ns, label, limit=1))
        self._nonempty_labels[ck] = exists
        return exists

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
        use_node_cache = _perf_on("PROVENANT_PERF_NODE_CACHE")
        gate = self._seek_gate if _perf_on("PROVENANT_PERF_EDGE_OPT") else asyncio.Semaphore(_SEEK_CONCURRENCY)

        async def seek(word: str) -> list[str]:
            ck = (ns, self._epoch, word)
            if use_node_cache and (hit := self._token_cache.get(ck)) is not None:
                return hit
            async with gate:
                rows = await HydraDBStore.match_nodes(
                    self, ns, NAME_TOKEN_LABEL, equals={"token": word}, limit=SEED_LIMIT_PER_TERM
                )
            eids = [str(r["eid"]) for r in rows]
            if use_node_cache:
                if len(self._token_cache) >= _EDGE_CACHE_MAX:
                    self._token_cache.clear()
                self._token_cache[ck] = eids
            return eids

        ids = sorted({eid for part in await asyncio.gather(*(seek(w) for w in words)) for eid in part})
        if not ids:
            return []
        if use_node_cache:
            return await self.match_nodes(ns, L_ENTITY, any_of={"id": ids}, limit=len(ids))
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
        if not await self._label_exists(ns, label):
            return []
        lists = dict(any_of or {})
        if (
            _perf_on("PROVENANT_PERF_NODE_CACHE")
            and order_by == "id"
            and id_gt is None
            and len(lists) == 1
            and "id" in lists
            and not (set(lists) & set(equals or {}))
        ):
            ids = list(dict.fromkeys(lists["id"]))
            if not ids:
                return []
            shape = repr(sorted((equals or {}).items()))
            cached: list[dict] = []
            missing: list[str] = []
            for eid in ids:
                ck = ("id", ns, self._epoch, label, shape, str(eid))
                if ck in self._node_cache:
                    if (hit := self._node_cache[ck]) is not None:
                        cached.append(hit)
                else:
                    missing.append(str(eid))
            if missing:
                fetched = await HydraDBStore.match_nodes(
                    self, ns, label, equals=equals, any_of={"id": missing}, limit=len(missing)
                )
                by_id = {str(d["id"]): d for d in fetched}
                if len(self._node_cache) + len(missing) >= _EDGE_CACHE_MAX:
                    self._node_cache.clear()
                for eid in missing:
                    row = by_id.get(eid)
                    self._node_cache[("id", ns, self._epoch, label, shape, eid)] = row
                    if row is not None:
                        cached.append(row)
            cached.sort(key=lambda d: str(d["id"]))
            return cached[skip : skip + limit]
        if order_by != "id" or id_gt is not None or len(lists) != 1 or "id" in lists or set(lists) & set(equals or {}):
            return await super().match_nodes(
                ns, label, equals=equals, any_of=any_of, order_by=order_by, skip=skip, limit=limit, id_gt=id_gt
            )
        ((key, values),) = lists.items()
        gate = self._seek_gate if _perf_on("PROVENANT_PERF_EDGE_OPT") else asyncio.Semaphore(_SEEK_CONCURRENCY)

        shape = repr(sorted((equals or {}).items()))

        async def seek(value: Any) -> list[dict]:
            ck = ("node", ns, self._epoch, label, key, repr(value), shape)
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
        if _perf_on("PROVENANT_PERF_EMPTY_LABELS"):
            if not await self._label_exists(ns, from_label):
                return []
            if (to_label := kw.get("to_label")) is not None and not await self._label_exists(ns, to_label):
                return []
        else:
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
        if not ids:
            return []
        skip, limit = int(kw.get("skip") or 0), int(kw.get("limit") or 1000)
        one = "from_id" if side == "from_in" else "to_id"
        base = {k: v for k, v in kw.items() if k not in ("from_in", "to_in", "from_id", "to_id", "skip", "limit")}
        edge_opt = _perf_on("PROVENANT_PERF_EDGE_OPT")
        gate = self._seek_gate if edge_opt else asyncio.Semaphore(_SEEK_CONCURRENCY)
        ob = "id" if kw.get("order_by", "id") == "id" else kw["order_by"]
        key = _edge_sort_key(ob)
        shape = repr(sorted(base.items()))

        async def seek(eid: str) -> list[tuple[tuple[str, ...], dict]]:
            ck = (
                ("s", ns, self._epoch, from_label, one, eid, shape)
                if edge_opt
                else (ns, self._epoch, from_label, one, eid, shape)
            )
            if edge_opt and (hit := self._edge_cache.get(ck)) is not None:
                return hit  # type: ignore[return-value]
            if not edge_opt and (hit_raw := self._edge_cache.get(ck)) is not None:
                return [(key(e), e) for e in hit_raw]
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
            if not edge_opt:
                if complete:
                    if len(self._edge_cache) >= _EDGE_CACHE_MAX:
                        self._edge_cache.clear()
                    self._edge_cache[ck] = out
                return [(key(e), e) for e in out]
            keyed = sorted(((key(e), e) for e in out), key=operator.itemgetter(0))
            if complete:  # only a whole edge list is reusable for another skip/limit
                if len(self._edge_cache) >= _EDGE_CACHE_MAX:
                    self._edge_cache.clear()  # ponytail: wholesale reset, LRU if hit rate ever matters
                self._edge_cache[ck] = keyed  # type: ignore[assignment]
            return keyed

        parts = await asyncio.gather(*(seek(i) for i in ids))
        if not edge_opt:
            merged = sorted((e for part in parts for _, e in part), key=key)
            return merged[skip : skip + limit]
        if len(parts) == 1:
            return [e for _, e in parts[0][skip : skip + limit]]
        return [
            e
            for _, e in itertools.islice(
                heapq.merge(*(p for p in parts if p), key=operator.itemgetter(0)), skip, skip + limit
            )
        ]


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


async def check_answerable_fast(
    graph: SelfGraph,
    question: str,
    *,
    terms: list[str] | None,
    depth: int,
    as_of: Any = None,
) -> Any:
    """Cached BFS answerability that mirrors SelfGraph reachability exactly.

    Uses an epoch-keyed adjacency cache and reuses fetched neighborhoods in `retrieve()`.
    Falls back to `graph.check_answerable` whenever a term is missing from seeds, a non-hub
    path cannot be proved, `as_of` is set, or the name index is inactive. The reach test
    mirrors `selfgraph.retrieval._reaches`: a hub may start or end a path but never be an
    intermediate node, and a path spans at most `depth` hops.
    """
    store = getattr(graph, "store", None)
    if (
        as_of is not None
        or not isinstance(store, SeekingHydraDBStore)
        or not store.name_index_ready
        or not terms
        or not _perf_on("PROVENANT_PERF_FAST_ANSWERABLE")
    ):
        return await graph.check_answerable(question, terms=terms, as_of=as_of, depth=depth)

    import selfgraph.retrieval as sg_ret
    from selfgraph.models import AnswerabilityReport, TermCoverage

    ns = graph.namespace
    found, _, _ = await sg_ret._seed(graph, ns, " ".join([question, *terms]), sg_ret._MAX_POOL, "bm25", None, None)
    entities = [e for e, _ in found if not e.placeholder]
    linked: dict[str, set[str]] = {}
    coverage: list[TermCoverage] = []

    for term in terms:
        folded = sg_ret._fold(term).strip()
        runs = sg_ret._word_runs(folded)
        words = [t for t in runs if t not in sg_ret._STOPWORDS]
        exact = len(folded) == 1 or (bool(runs) and not words)
        if exact:
            matched = {e.id for e in entities if any(sg_ret._fold(n).strip() == folded for n in (e.name, *e.aliases))}
        else:
            matched = {e.id for e in entities if words and any(sg_ret._covers(words, n) for n in (e.name, *e.aliases))}
        # Alias fallback: a term like "Hill" matches "Tyreek Hill" when every term word is in the name.
        # It never overrides an exact match, and it needs one word of 5+ letters to stay conservative.
        if not matched and words and any(len(wd) >= 5 for wd in words):
            wanted = set(words)
            matched = {
                e.id
                for e in entities
                if any(
                    wanted <= set(sg_ret._word_runs(sg_ret._fold(n)))
                    for n in (e.name, *e.aliases)
                    if sg_ret._fold(n).strip()
                )
            }
        if not matched:
            # Term could be schema/relation/property or 1+ hop entity: run exact full check (warm cache still helps)
            return await graph.check_answerable(question, terms=terms, as_of=as_of, depth=depth)
        linked[term] = matched
        coverage.append(
            TermCoverage(term=term, status="entity", matches=sorted(matched)[: sg_ret._MAX_MATCHES], certified=False)
        )

    pairs = [(a, b) for i, a in enumerate(linked) for b in list(linked)[i + 1 :]]
    if not pairs:
        return AnswerabilityReport(
            question=question,
            verdict="answerable",
            terms=coverage,
            missing=[],
            connected=True,
            hub_only=[],
            truncated=True,
        )

    epoch = store.epoch

    async def get_adj(node_ids: Iterable[str]) -> dict[str, list[Any]]:
        req = list(dict.fromkeys(node_ids))
        missing_ids = [nid for nid in req if (ns, epoch, nid) not in store._adj_cache]
        if missing_ids:
            fetched = await sg_ret._neighbors(graph, ns, missing_ids, None)
            if len(store._adj_cache) + len(missing_ids) >= _EDGE_CACHE_MAX:
                store._adj_cache.clear()
            for nid, rels in fetched.items():
                store._adj_cache[(ns, epoch, nid)] = rels
        return {nid: store._adj_cache.get((ns, epoch, nid), []) for nid in req}

    async def reaches_non_hub(start_set: set[str], goal_set: set[str]) -> bool:
        """Mirror `selfgraph.retrieval._reaches` over cached adjacency lists."""
        if start_set & goal_set:
            return True
        seen = set(start_set)
        level = list(start_set)
        for _ in range(depth):
            if not level:
                return False
            adj_map = await get_adj(level)
            following: list[str] = []
            for node in level:
                rels = adj_map.get(node, ())
                if len(rels) >= sg_ret.HUB_DEGREE and node not in start_set:
                    continue
                for rel in rels:
                    other = rel.to_entity if rel.from_entity == node else rel.from_entity
                    if other in goal_set:
                        return True
                    if other not in seen:
                        seen.add(other)
                        following.append(other)
            level = following
        return False

    for a, b in pairs:
        if not await reaches_non_hub(linked[a], linked[b]):
            # Could be disconnected, hub-only, or boundary degree difference: verify via exact SelfGraph path.
            return await graph.check_answerable(question, terms=terms, as_of=as_of, depth=depth)

    return AnswerabilityReport(
        question=question,
        verdict="answerable",
        terms=coverage,
        missing=[],
        connected=True,
        hub_only=[],
        truncated=True,
    )
