"""The gate's decision, its replay stubs and the pgvector/FAISS agreement (the last needs PostgreSQL)."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from eval_gate import (  # noqa: E402
    CHECKED,
    Cassette,
    Vectors,
    case_diff,
    drifted,
    regressions,
    setting_changes,
    summary_markdown,
)
from failure_analysis import classify, every_sentence_in  # noqa: E402

from provenant.baselines.index import Chunk  # noqa: E402

BASE = {"s": dict.fromkeys(CHECKED, 0.5)}


def test_equal_or_better_metrics_pass() -> None:
    assert regressions(BASE, BASE) == []
    assert regressions({"s": dict.fromkeys(CHECKED, 0.9)}, BASE) == []


def test_any_lower_metric_or_missing_system_fails() -> None:
    worse = {"s": {**BASE["s"], "hits@4": 0.4}}
    assert regressions(worse, BASE) == ["s: hits@4 0.5000 -> 0.4000"]
    assert regressions({}, BASE) == ["s: not measured"]


def test_the_case_diff_names_each_case_that_changed() -> None:
    base = {"s": {"q1": True, "q2": False, "q3": True}}
    now = {"s": {"q1": False, "q2": True, "q3": True}}
    diff = case_diff(now, base)
    assert diff == ["s q1: pass -> fail", "s q2: fail -> pass"]
    page = summary_markdown({"s": dict.fromkeys(CHECKED, 0.5)}, diff, ["s: hits@4 lower"])
    assert "FAIL" in page and "- s q1: pass -> fail" in page and "REGRESSION s: hits@4 lower" in page


def test_a_changed_generation_setting_is_a_failure() -> None:
    recorded = {"temperature": 0.0, "max_tokens": 256, "model": "m"}
    assert setting_changes({"temperature": 0.0, "max_tokens": 256}, recorded) == []
    assert setting_changes({"temperature": 0.0, "max_tokens": 64}, recorded) == [
        "generation setting max_tokens changed: 256 -> 64 (record again)"
    ]


def test_a_retrieved_article_without_the_needed_sentence_is_a_retrieval_miss() -> None:
    wrong = {"error": None, "official": False, "gold_null": False, "abstained": False, "doc_recall": 1.0}
    assert not every_sentence_in(["The article says other things."], ["Acme bought Globex."])
    assert every_sentence_in(["Then Acme bought\nGlobex. More."], ["Acme bought Globex."])
    assert classify(wrong, sentences_present=False) == "sentence_miss"
    assert classify(wrong, sentences_present=True) == "misread"
    assert classify({**wrong, "doc_recall": 0.5}, sentences_present=False) == "article_miss"


def test_a_changed_embedding_is_found() -> None:
    a, b = np.array([1.0, 0.0], dtype="float32"), np.array([0.6, 0.8], dtype="float32")
    assert drifted(np.stack([a, b]), [a.astype("float16"), b.astype("float16")]) == 0
    assert drifted(np.stack([b, b]), [a, b]) == 1
    assert drifted(np.zeros((2, 3), dtype="float32"), [a, b]) == 2  # another size of vector


async def test_replay_counts_a_prompt_or_text_that_was_not_recorded() -> None:
    tape = Cassette({}, {"model": "x"})
    c = await tape.complete([{"role": "user", "content": "new"}], purpose="generation")
    assert "CASSETTE_MISS" in c.text and tape.misses == 1
    vectors = Vectors({"k": np.zeros(3, dtype="float16")})
    await vectors.embed(["never recorded"], purpose="q")
    assert vectors.misses == 1


def test_pgvector_returns_the_same_ranking_as_faiss() -> None:
    dsn = os.environ.get("PROVENANT_PG_DSN")
    if not dsn:
        pytest.skip("PROVENANT_PG_DSN not set (PostgreSQL with pgvector)")
    import faiss

    from provenant.pgindex import PgVectorIndex

    rng = np.random.default_rng(42)
    vecs = rng.normal(size=(200, 16)).astype("float32")
    vecs /= np.linalg.norm(vecs, axis=1, keepdims=True)
    chunks = [Chunk(f"c{i:03d}", f"d{i}", f"u{i}", "s", "2023-10-01", "t", f"text {i}") for i in range(len(vecs))]
    pg = PgVectorIndex(dsn, "test_chunks")
    pg.build(chunks, vecs)
    flat = faiss.IndexFlatIP(16)
    flat.add(vecs)
    for q in vecs[:5]:
        scores, ids = flat.search(q.reshape(1, -1), 6)
        got = pg.search(q, 6)
        assert [c.chunk_id for c, _ in got] == [f"c{i:03d}" for i in ids[0]]
        assert np.allclose([s for _, s in got], scores[0], atol=1e-5)
    assert pg.search(vecs[0], 1)[0][0] == chunks[0]
    pg.conn.execute("DROP TABLE test_chunks")
    pg.close()
