"""Deterministic scoring. Identical code path for every system.

Answer metrics
  official_acc : the MultiHop-RAG repo's qa_evaluate.py rule (any shared whitespace token, lowercased)
  em / f1      : SQuAD-style normalised exact match and token F1 (stricter, reported alongside)
Abstention     : positives = null_query questions; predicted positive = system said "Insufficient information"
Retrieval      : the repo's retrieval_evaluate.py rule (gold evidence `fact` contained in a retrieved passage,
                 whitespace removed) -> Hits@4, Hits@10, MRR@10, MAP@10; plus article-level recall of gold URLs.
                 Null queries have no evidence and are excluded, as in the official script.
Citations      : selfgraph.check_citations over the exact records each generator saw.
"""

from __future__ import annotations

import math
import random
import re
import string
from collections import Counter, defaultdict
from collections.abc import Iterable
from typing import Any

from .config import SEED
from .dataset import QUESTION_TYPES, GoldRecord
from .systems import SystemAnswer

_ARTICLES = re.compile(r"\b(a|an|the)\b")
_PUNCT = str.maketrans("", "", string.punctuation + "“”‘’")


def normalize(s: str) -> str:
    s = s.lower().translate(_PUNCT)
    return " ".join(_ARTICLES.sub(" ", s).split())


def official_match(pred: str, gold: str) -> bool:
    """qa_evaluate.py: bool(set(pred.lower().split()) & set(gold.lower().split()))."""
    return bool(set(pred.lower().split()) & set(gold.lower().split()))


def exact_match(pred: str, gold: str) -> bool:
    return normalize(pred) == normalize(gold)


def token_f1(pred: str, gold: str) -> float:
    p, g = normalize(pred).split(), normalize(gold).split()
    if not p or not g:
        return float(p == g)
    common = Counter(p) & Counter(g)
    same = sum(common.values())
    if same == 0:
        return 0.0
    prec, rec = same / len(p), same / len(g)
    return 2 * prec * rec / (prec + rec)


def _squash(s: str) -> str:
    return s.replace(" ", "").replace("\n", "")


def retrieval_scores(passages: list[str], facts: list[str]) -> dict[str, float]:
    """Exactly the official per-query computation over the ranked passages."""
    gold = [_squash(f) for f in facts if f.strip()]
    retrieved = [_squash(p) for p in passages]
    hits10 = hits4 = False
    ap_sum, first, found = 0.0, None, []
    for rank, item in enumerate(retrieved[:11], start=1):
        if any(g in item for g in gold) and rank <= 10:
            hits10 = True
            first = first or rank
            hits4 = hits4 or rank <= 4
            count = 0
            for g in gold:
                if g in item and g not in found:
                    count += 1
                    found.append(g)
            ap_sum += count / rank
    return {
        "hits@4": float(hits4),
        "hits@10": float(hits10),
        "mrr@10": 1 / first if first else 0.0,
        "map@10": ap_sum / min(len(gold), 10) if gold else 0.0,
    }


def percentile(xs: list[float], q: float) -> float:
    if not xs:
        return float("nan")
    ys = sorted(xs)
    idx = (len(ys) - 1) * q
    lo, hi = math.floor(idx), math.ceil(idx)
    return ys[lo] + (ys[hi] - ys[lo]) * (idx - lo)


def _mean(xs: Iterable[float]) -> float:
    xs = list(xs)
    return sum(xs) / len(xs) if xs else 0.0


def score_one(ans: SystemAnswer, gold: GoldRecord, url_of: dict[str, str]) -> dict[str, Any]:
    pred = ans.answer
    row: dict[str, Any] = {
        "qid": gold.qid,
        "question_type": gold.question_type,
        "official": official_match(pred, gold.answer),
        "em": exact_match(pred, gold.answer),
        "f1": token_f1(pred, gold.answer),
        "abstained": ans.abstained,
        "gold_null": gold.question_type == "null_query",
        "latency_ms": ans.latency_ms,
        "retrieval_ms": ans.retrieval_ms,
        "usd": ans.usage.usd,
        "prompt_tokens": ans.usage.prompt_tokens,
        "completion_tokens": ans.usage.completion_tokens,
        "error": ans.error,
    }
    if not ans.abstained:
        row["citation_resolve"] = bool(ans.citations.get("all_citations_resolve"))
        row["citation_ok"] = bool(ans.citations.get("ok"))
    if gold.evidence:
        passages = [it.text for it in ans.context if it.kind == "passage"]
        row["retrieval"] = retrieval_scores(passages, [e.fact for e in gold.evidence])
        gold_urls = {e.url for e in gold.evidence if e.url}
        got = {url_of.get(d, "") for d in ans.retrieved_doc_ids}
        row["doc_recall"] = len(gold_urls & got) / len(gold_urls) if gold_urls else 0.0
    return row


def aggregate(rows: list[dict[str, Any]]) -> dict[str, Any]:
    n = len(rows)
    out: dict[str, Any] = {"n": n}
    for key in ("official", "em", "f1"):
        out[key] = round(_mean(float(r[key]) for r in rows), 4)
    out["by_type"] = {
        qt: {
            "n": len(sub),
            "official": round(_mean(float(r["official"]) for r in sub), 4),
            "em": round(_mean(float(r["em"]) for r in sub), 4),
            "f1": round(_mean(r["f1"] for r in sub), 4),
        }
        for qt in QUESTION_TYPES
        if (sub := [r for r in rows if r["question_type"] == qt])
    }
    tp = sum(r["abstained"] and r["gold_null"] for r in rows)
    fp = sum(r["abstained"] and not r["gold_null"] for r in rows)
    fn = sum(not r["abstained"] and r["gold_null"] for r in rows)
    p = tp / (tp + fp) if tp + fp else 0.0
    rc = tp / (tp + fn) if tp + fn else 0.0
    out["abstention"] = {
        "precision": round(p, 4),
        "recall": round(rc, 4),
        "f1": round(2 * p * rc / (p + rc), 4) if p + rc else 0.0,
        "abstained": sum(r["abstained"] for r in rows),
        "zero_token_gate_abstentions": sum(
            1 for r in rows if r["abstained"] and int(r.get("prompt_tokens") or 0) == 0
        ),
        "over_abstained_on_answerable": fp,
    }
    ret = [r for r in rows if "retrieval" in r]
    out["retrieval"] = (
        {k: round(_mean(r["retrieval"][k] for r in ret), 4) for k in ("hits@4", "hits@10", "mrr@10", "map@10")}
        if ret
        else {}
    )
    out["retrieval"]["doc_recall"] = round(_mean(r["doc_recall"] for r in ret), 4) if ret else 0.0
    out["retrieval"]["n"] = len(ret)
    cited = [r for r in rows if "citation_resolve" in r]
    out["citations"] = {
        "answered": len(cited),
        "integrity_rate": round(_mean(float(r["citation_resolve"]) for r in cited), 4),
        "strict_support_rate": round(_mean(float(r["citation_ok"]) for r in cited), 4),
    }
    lat = [r["latency_ms"] for r in rows]
    out["latency_ms"] = {
        "mean": round(_mean(lat), 1),
        "p50": round(percentile(lat, 0.5), 1),
        "p95": round(percentile(lat, 0.95), 1),
        "retrieval_p50": round(percentile([r["retrieval_ms"] for r in rows], 0.5), 1),
    }
    out["cost"] = {
        "usd_per_query": round(_mean(r["usd"] for r in rows), 6),
        "usd_total": round(sum(r["usd"] for r in rows), 6),
        "prompt_tokens_per_query": round(_mean(r["prompt_tokens"] for r in rows), 1),
        "completion_tokens_per_query": round(_mean(r["completion_tokens"] for r in rows), 1),
    }
    out["errors"] = sum(1 for r in rows if r.get("error"))
    return out


def paired_bootstrap(a: list[float], b: list[float], iters: int = 2000, seed: int = SEED) -> dict[str, float]:
    """Mean(a-b) with a 95% percentile CI, resampling questions with a fixed seed."""
    assert len(a) == len(b)
    if not a:
        return {"delta": 0.0, "ci_low": 0.0, "ci_high": 0.0}
    rng = random.Random(seed)
    n = len(a)
    diffs = [x - y for x, y in zip(a, b, strict=True)]
    stats = sorted(_mean(diffs[rng.randrange(n)] for _ in range(n)) for _ in range(iters))
    return {
        "delta": round(_mean(diffs), 4),
        "ci_low": round(stats[int(0.025 * iters)], 4),
        "ci_high": round(stats[int(0.975 * iters)], 4),
    }


def compare(per_system_rows: dict[str, list[dict[str, Any]]], ours: str) -> dict[str, Any]:
    out: dict[str, Any] = {}
    base_rows = per_system_rows.get(ours)
    if not base_rows:
        return out
    by_q = {r["qid"]: r for r in base_rows}
    for name, rows in per_system_rows.items():
        if name == ours:
            continue
        common = [r for r in rows if r["qid"] in by_q]
        out[f"{ours}_vs_{name}"] = {
            metric: paired_bootstrap(
                [float(by_q[r["qid"]][metric]) for r in common], [float(r[metric]) for r in common]
            )
            for metric in ("official", "em", "f1")
        }
    return out


def group_rows(rows: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    g: dict[str, list[dict[str, Any]]] = defaultdict(list)
    for r in rows:
        g[r["system"]].append(r)
    return g
