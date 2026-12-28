"""How often does screening find a listed name, and how often does it raise a false alarm? All real data.

    python scripts/screen_eval.py --snapshot      # once: save today's lists for the evaluation
    python scripts/screen_eval.py                 # writes results/screening/report.{json,md}
    python scripts/screen_eval.py --vectors       # also measure vector search (needs the embedding model)
    python scripts/screen_eval.py --check         # exit 1 if the committed numbers do not reproduce

Finding: 700 or so people, companies and ships are on both the UK and the US list, linked by a passport,
registration or IMO number. The two governments often spell them differently. The query is one government's
main name; the index holds only the other government's list. Nothing is made up or changed by hand.

False alarms: 5,000 active UK company names (Companies House, sampled from all of them), checked against both
lists. A company whose name is exactly a listed name is counted apart.

Fair comparison: for each method and level, the threshold is the lowest one that keeps false alarms at or under
the level's budget on the development half (strong 1%, possible 2%). Detection and false alarms are measured on
the other half. The product must use exactly the two thresholds chosen for it here: --check fails if not.

Short names: every UK-listed person whose main name has three or more words, asked by first and family name only.
"""

from __future__ import annotations

import argparse
import gzip
import hashlib
import json
import platform
import sys
import time
from collections import defaultdict
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np
from rapidfuzz import fuzz, process

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))

from provenant.sanctions.lists import Entry, load, read_snapshot, write_snapshot  # noqa: E402
from provenant.sanctions.match import CANDIDATES, Index, fuse, normalise, trigrams  # noqa: E402
from provenant.sanctions.service import POSSIBLE, STRONG  # noqa: E402

SNAPSHOT = ROOT / "data" / "screening" / "snapshot.jsonl.gz"
COMPANIES = ROOT / "data" / "screening" / "uk-companies-sample.txt.gz"
OUT = ROOT / "results" / "screening"
README = ROOT / "README.md"
START, END = "<!-- SCREEN:START -->", "<!-- SCREEN:END -->"
BUDGETS = {"strong": 0.01, "possible": 0.02}  # false alarms allowed on the development half, by level
GRID = [x / 2 for x in range(100, 201)]  # 50.0 to 100.0
EMBEDDING = "BAAI/bge-small-en-v1.5"
LABELS = {
    "exact": "Exact name (what a spreadsheet lookup does)",
    "plain_fuzzy": "Plain fuzzy matching of the whole name (the dumb baseline)",
    "words": "Word search (BM25), then word-by-word scoring",
    "letters": "Letter-triple search, then word-by-word scoring",
    "hybrid": "Both searches fused, then word-by-word scoring (the product)",
    "hybrid_vectors": "Both searches plus vector search, then the same scoring",
}


def half(key: str) -> str:
    return "dev" if hashlib.sha256(key.encode()).digest()[0] % 2 == 0 else "test"


def companies() -> tuple[dict[str, Any], list[str]]:
    with gzip.open(COMPANIES, "rt", encoding="utf-8") as f:
        lines = f.read().split("\n")
    return json.loads(lines[0]), [x for x in lines[1:] if x]


def linked_pairs(entries: list[Entry]) -> list[tuple[Entry, Entry]]:
    """(UK entry, US entry) that share an identifier held by exactly one entry on each list."""
    holders: dict[str, dict[str, list[Entry]]] = defaultdict(lambda: {"UK": [], "US": []})
    for e in entries:
        for key in e.identifiers:
            holders[key][e.source].append(e)
    pairs = {}
    for key in sorted(holders):
        uk, us = holders[key]["UK"], holders[key]["US"]
        if len(uk) == 1 and len(us) == 1:
            pairs[(uk[0].ref, us[0].ref)] = (uk[0], us[0])
    return [pairs[k] for k in sorted(pairs)]


class Ours:
    """The product's scorer behind one retrieval method."""

    def __init__(self, index: Index, method: str, vectors: Any = None) -> None:
        self.index, self.method, self.vectors = index, method, vectors

    def candidates(self, query: str) -> list[int]:
        if self.method != "hybrid_vectors":
            return self.index.candidates(query, method=self.method)
        norm = normalise(query)
        matrix, embed = self.vectors
        similarity = matrix @ embed(norm)
        near = [int(i) for i in np.argsort(-similarity, kind="stable")[:CANDIDATES]]
        words = self.index.words.top(norm.split(), CANDIDATES)
        letters = self.index.grams.top(trigrams(norm), CANDIDATES)
        return list(dict.fromkeys([*self.index.exact.get(norm, []), *fuse([words, letters, near], CANDIDATES)]))

    def best(self, query: str, entry: int | None = None) -> tuple[float, bool]:
        """(best score, was the entry among the candidates). With no entry: the best score of anything."""
        found = [j for j in self.candidates(query) if entry is None or self.index.names[j].entry == entry]
        return max((self.index.score(query, j) for j in found), default=0.0), bool(found)


def exact_scores(index: Index, queries: list[str], entries: list[int | None]) -> list[tuple[float, bool]]:
    out = []
    for query, entry in zip(queries, entries, strict=True):
        hits = [j for j in index.exact.get(normalise(query), []) if entry is None or index.names[j].entry == entry]
        out.append((100.0 if hits else 0.0, bool(hits)))
    return out


def fuzzy_scores(index: Index, queries: list[str], entries: list[int | None]) -> list[tuple[float, bool]]:
    """Every query against every listed name: no search step, so nothing can be missed by retrieval."""
    norms = [n.norm for n in index.names]
    matrix = process.cdist(
        [normalise(q) for q in queries], norms, scorer=fuzz.token_sort_ratio, workers=-1, dtype=np.float32
    )
    owner = np.array([n.entry for n in index.names])
    return [
        (float(row.max() if entry is None else row[owner == entry].max()), True)
        for row, entry in zip(matrix, entries, strict=True)
    ]


def scores_for(name: str, index: Index, vectors: Any) -> Callable[..., list[tuple[float, bool]]]:
    if name == "exact":
        return lambda q, e: exact_scores(index, q, e)
    if name == "plain_fuzzy":
        return lambda q, e: fuzzy_scores(index, q, e)
    method = Ours(index, name, vectors(index) if name == "hybrid_vectors" else None)
    return lambda q, e: [method.best(query, entry) for query, entry in zip(q, e, strict=True)]


def embedder() -> Callable[[Index], Any]:
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(EMBEDDING)

    def build(index: Index) -> Any:
        matrix = model.encode(
            [n.norm for n in index.names], normalize_embeddings=True, show_progress_bar=False, batch_size=256
        )
        return matrix, lambda q: model.encode([q], normalize_embeddings=True, show_progress_bar=False)[0]

    return build


def rate(values: list[bool]) -> float:
    return round(sum(values) / len(values), 4) if values else 0.0


def evaluate(entries: list[Entry], sample: list[str], names: list[str], vectors: Any = None) -> dict[str, Any]:
    by_source = {s: [e for e in entries if e.source == s] for s in ("UK", "US")}
    index = {s: Index(v) for s, v in by_source.items()}
    full = Index(entries)
    position = {s: {e.ref: i for i, e in enumerate(v)} for s, v in by_source.items()}

    # One case for each direction of each linked pair.
    cases = []
    for uk, us in linked_pairs(entries):
        for asked, target in ((uk, us), (us, uk)):
            known = {normalise(n) for n, _ in target.names}
            cases.append(
                {
                    "query": asked.primary,
                    "list": target.source,
                    "entry": position[target.source][target.ref],
                    "half": half(uk.ref),
                    "differs": normalise(asked.primary) not in known,
                    "kind": target.kind,
                }
            )
    listed = [c for c in sample if normalise(c) in full.exact]
    clean = [c for c in sample if normalise(c) not in full.exact]
    halves = [half(c) for c in clean]

    result: dict[str, Any] = {
        "linked_cases": len(cases),
        "linked_cases_spelled_differently": sum(c["differs"] for c in cases),
        "companies": len(sample),
        "companies_with_exactly_a_listed_name": len(listed),
        "false_alarm_budgets": BUDGETS,
        "methods": {},
    }
    for name in names:
        found: list[tuple[float, bool]] = [(0.0, False)] * len(cases)
        for source in ("UK", "US"):
            at = [i for i, c in enumerate(cases) if c["list"] == source]
            scored = scores_for(name, index[source], vectors)(
                [cases[i]["query"] for i in at], [cases[i]["entry"] for i in at]
            )
            for i, value in zip(at, scored, strict=True):
                found[i] = value
        alarms = [s for s, _ in scores_for(name, full, vectors)(clean, [None] * len(clean))]
        dev_alarms = [s for s, h in zip(alarms, halves, strict=True) if h == "dev"]
        test_alarms = [s for s, h in zip(alarms, halves, strict=True) if h == "test"]

        def detected(limit: float, differs: bool | None = None, found: list = found) -> float:
            return rate(
                [
                    s >= limit and s > 0
                    for (s, _), c in zip(found, cases, strict=True)
                    if c["half"] == "test" and (differs is None or c["differs"] == differs)
                ]
            )

        levels = {}
        for level, budget in BUDGETS.items():
            threshold = next((t for t in GRID if rate([s >= t for s in dev_alarms]) <= budget), 100.0)
            levels[level] = {
                "threshold": threshold,
                "test_found": detected(threshold),
                "test_found_when_spelled_differently": detected(threshold, True),
                "test_false_alarms": rate([s >= threshold for s in test_alarms]),
            }
        result["methods"][name] = {
            "levels": levels,
            "test_search_reached_the_entry": rate(
                [hit for (_, hit), c in zip(found, cases, strict=True) if c["half"] == "test"]
            ),
        }
        print(f"{name}: {json.dumps(result['methods'][name])}", flush=True)
    result["test_cases"] = sum(c["half"] == "test" for c in cases)
    result["test_cases_spelled_differently"] = sum(c["half"] == "test" and c["differs"] for c in cases)
    result["test_companies"] = halves.count("test")
    result["short_names"] = short_names(by_source["UK"], full)
    return result


def short_names(uk: list[Entry], full: Index) -> dict[str, Any]:
    """How often a listed person is flagged when asked by first and family name only."""
    at = {(e.source, e.ref): i for i, e in enumerate(full.entries)}
    ours = Ours(full, "hybrid")
    hits = []
    for e in uk:
        words = e.primary.split()
        if e.kind == "person" and len(words) >= 3:
            score, _ = ours.best(f"{words[0]} {words[-1]}", at[(e.source, e.ref)])
            hits.append(score >= POSSIBLE)
    return {"persons": len(hits), "flagged": rate(hits)}


def latency(entries: list[Entry], sample: list[str]) -> dict[str, float]:
    index = Index(entries)
    times = []
    for query in sample[:1000]:
        start = time.perf_counter()
        index.search(query)
        times.append((time.perf_counter() - start) * 1000)
    return {"queries": len(times), "p50_ms": round(float(np.percentile(times, 50)), 2),
            "p95_ms": round(float(np.percentile(times, 95)), 2)}  # fmt: skip


ROWS = (
    ("exact", "possible", "Exact lookup, as in a spreadsheet"),
    ("plain_fuzzy", "strong", "Plain fuzzy matching, 1% budget"),
    ("hybrid", "strong", "**This tool, STRONG level**, 1% budget"),
    ("plain_fuzzy", "possible", "Plain fuzzy matching, 2% budget"),
    ("hybrid", "possible", "**This tool, every flag (POSSIBLE and up)**, 2% budget"),
)


def table(r: dict[str, Any]) -> list[str]:
    out = ["| Method | Listed names found | Found when spelled differently | False alarms |", "|---|---|---|---|"]
    for name, level, label in ROWS:
        m = r["methods"][name]["levels"][level]
        out.append(
            f"| {label} | {m['test_found']:.1%} | {m['test_found_when_spelled_differently']:.1%} | "
            f"{m['test_false_alarms']:.2%} |"
        )
    return out


def page(report: dict[str, Any]) -> str:
    r = report["result"]
    versions = ", ".join(f"{k} {v['fetched_at'][:10]} ({v['entries']} entries)" for k, v in report["lists"].items())
    t = report["latency"]
    lines = [
        "# Screening accuracy on real data",
        "",
        "Generated by `python scripts/screen_eval.py`. Do not edit by hand.",
        f"Lists: {versions}.",
        f"Finding cases: {r['linked_cases']} (test half {r['test_cases']}; spelled differently "
        f"{r['test_cases_spelled_differently']}). False alarms: {r['test_companies']} real UK companies (test half).",
        "Thresholds are chosen on the development half, within the budget shown. All figures are the test half.",
        "",
        *table(r),
        "",
        "## Every method",
        "",
        "| Method | Level | Threshold | Found | Spelled differently | False alarms |",
        "|---|---|---|---|---|---|",
    ]
    for name, m in r["methods"].items():
        for level, v in m["levels"].items():
            lines.append(
                f"| {LABELS[name]} | {level} | {'-' if name == 'exact' else v['threshold']} | {v['test_found']:.1%} | "
                f"{v['test_found_when_spelled_differently']:.1%} | {v['test_false_alarms']:.2%} |"
            )
    lines += [
        "",
        f"Short names: {r['short_names']['flagged']:.1%} of {r['short_names']['persons']} UK-listed persons with "
        "three or more name words are flagged when asked by first and family name only.",
        "",
        f"One check takes {t['p50_ms']} ms at the median and {t['p95_ms']} ms at p95 on {report['machine']}.",
        "",
        "## Read this before you quote a number",
        "",
        "- Joining word search and letter search reaches a few more entries. It did not find more of them at the "
        "threshold than word search alone. Vector search did not help either, so the product does not use it.",
        "- The name rules were written while looking at development cases and at failures that a review found. "
        "The test half was measured before the review rules were added, so it is no longer untouched.",
        "",
        "## What these numbers do not show",
        "",
        "- A link by identifier can be wrong, and some pairs are renamed ships. They are not removed by hand.",
        "- Names in other alphabets are not transliterated. Such input is answered NOT CHECKED or matched as written.",
        "- False alarms are measured on company names, not on people's names.",
        "- Misspelled short names, initials and nicknames are not measured.",
        f"- {r['companies_with_exactly_a_listed_name']} sampled companies have exactly a listed name. "
        "A person must check such a case; it is not counted as a false alarm.",
    ]
    return "\n".join(lines) + "\n"


def with_block(text: str, report: dict[str, Any]) -> str:
    """The results table in README.md. This script writes it, so that no number is typed by hand."""
    r = report["result"]
    t = report["latency"]
    rows = [START, *table(r)]
    rows += [
        "",
        f"Measured on {r['test_cases']} test cases where one government's spelling is searched in the other's list, "
        f"and on {r['test_companies']} real UK companies for false alarms. A listed person asked by first and family "
        f"name only is flagged {r['short_names']['flagged']:.1%} of the time. One check takes {t['p50_ms']} ms at "
        "the median. Full report: `results/screening/report.md`.",
        END,
    ]
    head, rest = text.split(START, 1)
    return head + "\n".join(rows) + rest.split(END, 1)[1]


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--snapshot", action="store_true")
    ap.add_argument("--vectors", action="store_true")
    ap.add_argument("--check", action="store_true")
    args = ap.parse_args()
    if args.snapshot:
        entries, versions = load(ROOT / "data" / "screening" / "current")
        write_snapshot(SNAPSHOT, entries, versions)
        print(f"wrote {SNAPSHOT} ({SNAPSHOT.stat().st_size} bytes, {len(entries)} entries)")
        return 0
    entries, versions = read_snapshot(SNAPSHOT)
    head, sample = companies()
    names = [n for n in LABELS if n != "hybrid_vectors" or args.vectors]
    result = evaluate(entries, sample, names, embedder() if args.vectors else None)
    saved_file = OUT / "report.json"
    saved = json.loads(saved_file.read_text(encoding="utf-8")) if saved_file.exists() else {}
    if args.check:
        want = dict(saved["result"]["methods"])
        want.pop("hybrid_vectors", None)  # needs a model: not part of the check
        got = dict(result["methods"])
        same_rest = {k: v for k, v in saved["result"].items() if k != "methods"} == {
            k: v for k, v in result.items() if k != "methods"
        }
        readme = README.read_text(encoding="utf-8")
        chosen = got["hybrid"]["levels"]
        used = {"strong": STRONG, "possible": POSSIBLE}
        if wrong := {k: (v, chosen[k]["threshold"]) for k, v in used.items() if chosen[k]["threshold"] != v}:
            print(f"CHECK FAIL: the product's thresholds are not the chosen ones (used, chosen): {wrong}")
            return 1
        ok = want == got and same_rest and with_block(readme, saved) == readme
        print("CHECK PASS" if ok else "CHECK FAIL: the committed numbers do not reproduce")
        return 0 if ok else 1
    report = {
        "lists": versions,
        "companies": head,
        "result": result,
        "latency": latency(entries, sample),
        "machine": f"{platform.system()} {platform.machine()}",
    }
    OUT.mkdir(parents=True, exist_ok=True)
    saved_file.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    (OUT / "report.md").write_text(page(report), encoding="utf-8")
    README.write_text(with_block(README.read_text(encoding="utf-8"), report), encoding="utf-8")
    print(page(report))
    return 0


if __name__ == "__main__":
    sys.exit(main())
