"""Tiny fictional corpus (invented companies/people; nothing from the benchmark) + hand-written extractions."""

from __future__ import annotations

from datetime import UTC, datetime
from pathlib import Path

from selfgraph import SelfGraph

from provenant.extraction import (
    ArticleExtraction,
    ExtractedEntity,
    ExtractedRelation,
    ExtractionCache,
    ExtractionRecord,
)
from provenant.ingestion import load_graph
from provenant.schema import SCHEMA_VERSION
from tests.conftest import make_article

A1 = make_article(
    "Nimbus Robotics names Dana Ortiz chief executive",
    "Nimbus Robotics said Dana Ortiz will be its chief executive. Dana Ortiz previously ran sales.",
    "2023-01-05",
    source="Example Wire",
)
A2 = make_article(
    "Nimbus Robotics replaces CEO, buys Qubit Farms",
    "Lee Park became chief executive of Nimbus Robotics, replacing Dana Ortiz. "
    "Nimbus Robotics also acquired Qubit Farms, a farm-tech startup.",
    "2023-06-10",
    source="Ledger Daily",
)
A3 = make_article(
    "Qubit Farms founder Ari Stone joins Nimbus",
    "Ari Stone, who founded Qubit Farms, now works for Nimbus Robotics.",
    "2023-07-01",
    source="Example Wire",
)

E = ExtractedEntity
R = ExtractedRelation
EXTRACTIONS = {
    A1.doc_id: ArticleExtraction(
        entities=[E(name="Nimbus Robotics", type="Organization"), E(name="Dana Ortiz", type="Person")],
        relations=[
            R(
                source="Dana Ortiz",
                relation="CEO_OF",
                target="Nimbus Robotics",
                quote="Dana Ortiz will be its chief executive",
            )
        ],
    ),
    A2.doc_id: ArticleExtraction(
        entities=[
            E(name="Nimbus Robotics", type="Organization"),
            E(name="Lee Park", type="Person"),
            E(name="Dana Ortiz", type="Person"),
            E(name="Qubit Farms", type="Organization"),
        ],
        relations=[
            R(
                source="Lee Park",
                relation="CEO_OF",
                target="Nimbus Robotics",
                quote="Lee Park became chief executive of Nimbus Robotics",
            ),
            R(
                source="Nimbus Robotics",
                relation="ACQUIRED",
                target="Qubit Farms",
                quote="Nimbus Robotics also acquired Qubit Farms",
            ),
        ],
    ),
    A3.doc_id: ArticleExtraction(
        entities=[
            E(name="Ari Stone", type="Person"),
            E(name="Qubit Farms", type="Organization"),
            E(name="Nimbus Robotics", type="Organization"),
        ],
        relations=[
            R(source="Ari Stone", relation="FOUNDED", target="Qubit Farms", quote="Ari Stone, who founded Qubit Farms"),
            R(
                source="Ari Stone",
                relation="WORKS_FOR",
                target="Nimbus Robotics",
                quote="now works for Nimbus Robotics",
            ),
        ],
    ),
}
ARTICLES = [A1, A2, A3]


def records() -> dict[str, ExtractionRecord]:
    return {
        a.doc_id: ExtractionRecord(
            doc_id=a.doc_id,
            url=a.url,
            published_at=a.published_at,
            schema_version=SCHEMA_VERSION,
            extractor="fixture",
            extractor_hash="fixture",
            extraction=EXTRACTIONS[a.doc_id],
            created_at=datetime(2024, 1, 1, tzinfo=UTC),
        )
        for a in ARTICLES
    }


async def load_fixture(graph: SelfGraph, tmp: Path, articles: list | None = None) -> dict:  # type: ignore[type-arg]
    cache = ExtractionCache(tmp / "x.jsonl", tmp / "dlq.jsonl")
    return await load_graph(
        graph,
        list(articles or ARTICLES),
        records(),
        cache,
        manifest_path=tmp / f"manifest_{graph.namespace}.json",
        progress_every=0,
    )
