"""BM25, drift and the reranker API. A stub scorer stands in for the model: no torch, no download."""

from __future__ import annotations

import os

from fastapi.testclient import TestClient

from provenant.baselines.index import Chunk
from provenant.rerank import drift
from provenant.rerank.bm25 import BM25
from provenant.rerank.service import NotLoadedError, create_app


class WordOverlapScorer:
    name = "stub-word-overlap"

    def score(self, query: str, passages: list[str]) -> list[float]:
        return [float(len(set(query.lower().split()) & set(p.lower().split()))) for p in passages]


def test_bm25_puts_the_matching_document_first() -> None:
    docs = ["cats sleep all day", "acme acquired globex in may", "rain fell in austin"]
    assert BM25(docs).top("Who acquired Globex?", 3)[0] == 1
    assert len(BM25(docs).top("zzz", 2)) == 2


def test_psi_is_low_for_the_same_sample_and_high_for_a_shift() -> None:
    ref = [float(i % 20) for i in range(200)]
    assert drift.psi(ref, ref) < 0.01
    assert drift.psi(ref, [x + 15 for x in ref]) > drift.PSI_ALERT


def client() -> TestClient:
    os.environ.pop("PROVENANT_PG_DSN", None)
    reference = {
        "query_words": [float(8 + i % 10) for i in range(100)],
        "top_score": [float(i % 4) for i in range(100)],
    }
    return TestClient(create_app(WordOverlapScorer(), reference))


def test_rerank_orders_by_score_and_validates_input() -> None:
    with client() as c:
        r = c.post("/rerank", json={"query": "acme globex", "passages": ["rain", "acme bought globex"], "top_k": 1})
        assert r.json() == {"results": [{"index": 1, "score": 2.0}]}
        assert c.post("/rerank", json={"query": "x", "passages": []}).status_code == 422
        assert c.post("/rerank", json={"query": "x" * 3000, "passages": ["a"]}).status_code == 422
        assert c.post("/rerank", json={"query": "x", "passages": ["a"] * 51}).status_code == 422
        assert c.get("/health").json()["status"] == "ok"


def test_drift_endpoint_flags_simulated_short_queries() -> None:
    with client() as c:
        assert c.get("/drift").json()["status"] == "not_enough_data"
        for _ in range(60):  # simulated traffic: one-word queries that match nothing
            c.post("/rerank", json={"query": "hello", "passages": ["acme bought globex"]})
        report = c.get("/drift").json()
        assert report["status"] == "drift" and report["psi"]["query_words"] > drift.PSI_ALERT


def test_search_reranks_the_retrieved_chunks_and_is_off_without_a_database() -> None:
    chunks = [Chunk(f"c{i}", "d", "https://news.example", "Wire", "2023-10-01", "t", t) for i, t in enumerate(
        ["rain fell", "acme bought globex"]
    )]
    with TestClient(create_app(WordOverlapScorer(), search=lambda _q: chunks)) as c:
        got = c.post("/search", json={"query": "acme globex", "top_k": 1}).json()["results"]
        assert [r["chunk_id"] for r in got] == ["c1"]
        assert c.post("/search", json={"query": "x", "top_k": 99}).status_code == 422
        assert c.get("/docs").status_code == 404
    with client() as c:
        assert c.post("/search", json={"query": "acme"}).status_code == 503


def test_search_says_503_when_the_database_is_empty() -> None:
    def empty(_query: str) -> list[Chunk]:
        raise NotLoadedError("the database holds no articles yet: run scripts/pg_load.py")

    with TestClient(create_app(WordOverlapScorer(), search=empty)) as c:
        r = c.post("/search", json={"query": "acme"})
        assert r.status_code == 503 and "pg_load" in r.json()["detail"]
