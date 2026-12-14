"""Phase B: replay cached extractions into HydraDB, oldest article first.

Order matters. Because articles go in by publication date, a newer article's
"X is now CEO" retires the older CEO edge (schema max_count + contradiction=supersede),
and every fact carries event_time = the article's publication time. Re-running on the
same namespace writes nothing new (SelfGraph upserts are idempotent).
"""

from __future__ import annotations

import json
import time
from collections import Counter
from pathlib import Path
from typing import Any

from selfgraph import SelfGraph, entity_id

from .dataset import Article
from .extraction import ArticleExtraction, ExtractionCache, ExtractionRecord
from .graph_store import drop_name_index_marker

ARTICLE_TYPE = "Article"
PUBLISHER_TYPE = "Publisher"


def article_entity_id(article: Article) -> str:
    return f"article:{article.doc_id}"


def build_facts(article: Article, ext: ArticleExtraction) -> tuple[dict[str, Any], list[dict[str, str]]]:
    """Facts for one article + a list of structurally rejected items (for the DLQ, never silently dropped)."""
    rejected: list[dict[str, str]] = []
    entities: list[dict[str, Any]] = []
    by_name: dict[str, str] = {}
    for e in ext.entities:
        eid = entity_id(e.type, e.name)
        if eid in {x["id"] for x in entities}:
            existing = next(x for x in entities if x["id"] == eid)
            existing["aliases"] = sorted(set(existing.get("aliases", [])) | set(e.aliases))
        else:
            entities.append({"id": eid, "type": e.type, "name": e.name, "aliases": sorted(set(e.aliases))})
        by_name[e.name.casefold()] = eid
        for a in e.aliases:
            by_name.setdefault(a.casefold(), eid)

    art_id = article_entity_id(article)
    pub_id = entity_id(PUBLISHER_TYPE, article.source)
    entities.append({"id": pub_id, "type": PUBLISHER_TYPE, "name": article.source})
    entities.append(
        {
            "id": art_id,
            "type": ARTICLE_TYPE,
            "name": article.title,
            "properties": {
                "url": article.url,
                "published_at": article.published_at.isoformat(),
                "category": article.category,
                "source": article.source,
            },
        }
    )
    relations: list[dict[str, Any]] = [
        {"from_entity": pub_id, "type": "PUBLISHED", "to_entity": art_id, "evidence": [{"quote": article.title[:400]}]},
    ]
    for eid in sorted({x["id"] for x in entities} - {art_id, pub_id}):
        relations.append({"from_entity": art_id, "type": "MENTIONS", "to_entity": eid})
    for r in ext.relations:
        src_id, dst_id = by_name.get(r.source.casefold()), by_name.get(r.target.casefold())
        if not src_id or not dst_id:
            rejected.append({"reason": "endpoint_not_declared", "relation": f"{r.source}|{r.relation}|{r.target}"})
            continue
        if src_id == dst_id:
            rejected.append({"reason": "self_loop", "relation": f"{r.source}|{r.relation}|{r.target}"})
            continue
        rel: dict[str, Any] = {
            "from_entity": src_id,
            "type": r.relation,
            "to_entity": dst_id,
            "evidence": [{"quote": r.quote}],
        }
        if r.properties:
            rel["properties"] = {k: v for k, v in sorted(r.properties.items()) if str(k).strip()}
        relations.append(rel)
    return {"entities": entities, "relations": relations}, rejected


async def load_graph(
    graph: SelfGraph,
    articles: list[Article],
    records: dict[str, ExtractionRecord],
    cache: ExtractionCache,
    *,
    manifest_path: Path,
    progress_every: int = 25,
) -> dict[str, Any]:
    """Insert articles chronologically. Returns counts + per-article source versions (passage -> article map)."""
    ordered = sorted(articles, key=lambda a: (a.published_at, a.url))
    await drop_name_index_marker(graph.store, graph.namespace)  # writes follow: an old name index may miss them
    warnings: Counter[str] = Counter()
    versions: dict[str, str] = {}
    loaded, skipped, rejected_total = 0, 0, 0
    t0 = time.perf_counter()
    for i, art in enumerate(ordered, 1):
        rec = records.get(art.doc_id)
        if rec is None:
            skipped += 1  # extraction dead-lettered: article still absent from the graph, reported below
            continue
        facts, rejected = build_facts(art, rec.extraction)
        for rj in rejected:
            cache.dead_letter(art, "graph_load", json.dumps(rj))
        rejected_total += len(rejected)
        res = await graph.insert.text(
            art.text,
            source_id=art.doc_id,
            event_time=art.published_at,
            metadata={
                "url": art.url,
                "title": art.title,
                "source": art.source,
                "published_at": art.published_at.isoformat(),
                "category": art.category,
            },
            facts=facts,
        )
        if res.source_version:
            versions[res.source_version] = art.doc_id
        for w in res.warnings:
            warnings[w.code] += 1
        loaded += 1
        if progress_every and i % progress_every == 0:
            print(f"  loaded {i}/{len(ordered)} articles ({time.perf_counter() - t0:.0f}s)", flush=True)
    manifest = {
        "articles": {
            a.doc_id: {"url": a.url, "title": a.title, "source": a.source, "published_at": a.published_at.isoformat()}
            for a in ordered
        },
        "source_versions": versions,
    }
    manifest_path.parent.mkdir(parents=True, exist_ok=True)
    manifest_path.write_text(json.dumps(manifest, indent=1, sort_keys=True), encoding="utf-8")
    return {
        "loaded_articles": loaded,
        "skipped_articles_no_extraction": skipped,
        "rejected_relations": rejected_total,
        "insert_warnings": dict(sorted(warnings.items())),
        "load_seconds": round(time.perf_counter() - t0, 1),
    }
