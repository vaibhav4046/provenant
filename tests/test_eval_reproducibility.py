from __future__ import annotations

import json
import math
from pathlib import Path

import pytest

from provenant.dataset import QUESTION_TYPES, Evidence, GoldRecord, make_splits
from provenant.evaluator import (
    aggregate,
    compare,
    exact_match,
    official_match,
    paired_bootstrap,
    retrieval_scores,
    token_f1,
)
from provenant.report import render

RESULTS = Path(__file__).resolve().parents[1] / "results"


def _official_has_intersection(prediction: str, gold: str) -> bool:
    """Verbatim logic of MultiHop-RAG qa_evaluate.py (has_intersection on lower-cased text)."""
    prediction, gold = prediction.lower(), gold.lower()
    return bool(set(prediction.split()).intersection(gold.split()))


@pytest.mark.parametrize(
    "pred,gold",
    [
        ("Yes", "Yes"),
        ("yes.", "Yes"),
        ("No", "Yes"),
        ("Sam Altman", "Altman"),
        ("Insufficient information.", "Insufficient information."),
        ("", "Yes"),
    ],
)
def test_official_metric_matches_reference_script(pred: str, gold: str) -> None:
    assert official_match(pred, gold) == _official_has_intersection(pred, gold)


def test_strict_metrics() -> None:
    assert exact_match("The Nimbus.", "nimbus") and not exact_match("Nimbus Robotics", "Nimbus")
    assert token_f1("Nimbus Robotics", "Nimbus") == pytest.approx(2 / 3)
    assert token_f1("", "") == 1.0 and token_f1("x", "") == 0.0


def test_retrieval_scores_follow_official_rule() -> None:
    facts = ["Lee Park became chief executive", "Nimbus acquired Qubit"]
    passages = ["noise", "noise", "... Lee  Park became\nchief executive ...", "x", "Nimbus acquired Qubit Farms"]
    s = retrieval_scores(passages, facts)
    assert s["hits@4"] == 1.0 and s["hits@10"] == 1.0 and s["mrr@10"] == pytest.approx(1 / 3)
    assert s["map@10"] == pytest.approx((1 / 3 + 1 / 5) / 2)
    assert retrieval_scores([], facts)["hits@10"] == 0.0


def _gold(n_per_type: int = 60) -> list[GoldRecord]:
    out = []
    i = 0
    for qt in QUESTION_TYPES:
        for _ in range(n_per_type):
            out.append(
                GoldRecord(
                    qid=f"q{i:04d}",
                    query=f"q{i}",
                    answer="Yes",
                    question_type=qt,  # type: ignore[arg-type]
                    evidence=(Evidence(url="u", fact="f"),),
                )
            )
            i += 1
    return out


def test_splits_are_stratified_disjoint_and_deterministic() -> None:
    gold = _gold()
    dev, test = make_splits(gold)
    assert len(dev) == 200 and len(test) == len(gold) - 200 and not set(dev) & set(test)
    assert make_splits(gold) == (dev, test)
    by_type = {qt: sum(1 for g in gold if g.qid in set(dev) and g.question_type == qt) for qt in QUESTION_TYPES}
    assert set(by_type.values()) == {50}


def _rows(system: str, correct: list[bool]) -> list[dict]:
    return [
        {
            "qid": f"q{i}",
            "system": system,
            "question_type": QUESTION_TYPES[i % 4],
            "official": c,
            "em": c,
            "f1": float(c),
            "abstained": i % 4 == 3 and c,
            "gold_null": i % 4 == 3,
            "latency_ms": 100.0 + i,
            "retrieval_ms": 10.0,
            "usd": 0.001,
            "prompt_tokens": 1000,
            "completion_tokens": 20,
            "error": None,
            "citation_resolve": True,
            "citation_ok": c,
            "retrieval": {"hits@4": 1.0, "hits@10": 1.0, "mrr@10": 1.0, "map@10": 1.0},
            "doc_recall": 0.5,
        }
        for i, c in enumerate(correct)
    ]


def _no_nan(x: object) -> None:
    if isinstance(x, float):
        assert not math.isnan(x)
    elif isinstance(x, dict):
        for v in x.values():
            _no_nan(v)


def test_aggregate_and_report_are_well_formed() -> None:
    a = _rows("vector_rag", [i % 2 == 0 for i in range(40)])
    b = _rows("provenant_hydradb", [i % 3 != 0 for i in range(40)])
    m = {
        "splits": {"dev_200": {"vector_rag": aggregate(a), "provenant_hydradb": aggregate(b)}},
        "comparisons": {"dev_200": compare({"vector_rag": a, "provenant_hydradb": b}, "provenant_hydradb")},
    }
    _no_nan(m)
    md = render(m, [])
    assert "| `vector_rag` |" in md and "provenant_hydradb_vs_vector_rag" in md
    assert paired_bootstrap([1, 1, 0], [0, 0, 0]) == paired_bootstrap([1, 1, 0], [0, 0, 0])


def test_report_without_results_says_tbd() -> None:
    from provenant.report import headline_table

    assert "TBD" in headline_table({}, "all_2556")


@pytest.mark.skipif(not (RESULTS / "metrics.json").exists(), reason="no real results yet")
def test_committed_metrics_are_complete_and_in_sync_with_report() -> None:
    metrics = json.loads((RESULTS / "metrics.json").read_text())
    _no_nan(metrics)
    assert metrics["meta"]["contract"]["temperature"] == 0
    for split in metrics["splits"].values():
        for m in split.values():
            assert 0 <= m["official"] <= 1 and m["n"] > 0
    traces_path = RESULTS / "failure_traces.json"
    traces = json.loads(traces_path.read_text()) if traces_path.exists() else []
    # The report contains UTF-8 characters (e.g. Δ). Windows defaults to cp1252, which corrupts the read.
    saved = (RESULTS / "report.md").read_text(encoding="utf-8")
    assert saved == render(metrics, traces), "report.md is stale: re-run run_eval"
