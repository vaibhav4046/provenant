"""Fetch the official MultiHop-RAG files, verify SHA256, inspect edge cases, write splits.

Sources tried in order (all serve byte-identical files, pinned by hash):
  1. Hugging Face  yixuantt/MultiHopRAG @ 71ac0d0 (the authors' dataset repo)
  2. GitHub LFS    yixuantt/MultiHop-RAG @ 3dd4d4e dataset/*.json (removed from the repo later)
  3. --from DIR    a local folder that already holds corpus.json + MultiHopRAG.json
Anything whose SHA256 differs from the official pin is rejected.
"""

from __future__ import annotations

import argparse
import collections
import json
import re
import shutil
import sys
from pathlib import Path

import httpx

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from provenant.config import get_settings  # noqa: E402
from provenant.dataset import (  # noqa: E402
    EXPECTED_DOCS,
    EXPECTED_QUERIES,
    OFFICIAL_SHA256,
    OFFICIAL_SIZES,
    QUESTION_TYPES,
    load_corpus,
    load_gold,
    parse_published_at,
    sha256_file,
    write_splits,
)
from provenant.tokens import count_tokens  # noqa: E402

HF = "https://huggingface.co/datasets/yixuantt/MultiHopRAG/resolve/71ac0d0bd1f951d2d6b70311f7d2ae404e1ffa82/{name}"
GH_LFS = "https://media.githubusercontent.com/media/yixuantt/MultiHop-RAG/3dd4d4e79fc9843008b8f832da99086a82f1a805/dataset/{name}"


def fetch(name: str, dest: Path, local: Path | None) -> str:
    if dest.exists() and sha256_file(dest) == OFFICIAL_SHA256[name]:
        return "cached"
    if local is not None:
        src = local / name
        if src.exists() and sha256_file(src) == OFFICIAL_SHA256[name]:
            shutil.copyfile(src, dest)
            return f"local:{src}"
    errors = []
    for template in (HF, GH_LFS):
        url = template.format(name=name)
        tmp = dest.with_suffix(".part")
        try:
            with httpx.stream("GET", url, follow_redirects=True, timeout=httpx.Timeout(10, read=120)) as r:
                r.raise_for_status()
                with tmp.open("wb") as f:
                    for chunk in r.iter_bytes():
                        f.write(chunk)
        except httpx.HTTPError as exc:
            errors.append(f"{url}: {exc}")
            continue
        digest = sha256_file(tmp)
        if digest != OFFICIAL_SHA256[name]:
            tmp.unlink(missing_ok=True)
            errors.append(f"{url}: sha256 {digest} != official")
            continue
        tmp.replace(dest)
        return url
    raise SystemExit(
        f"could not fetch {name}:\n  " + "\n  ".join(errors) + "\nDownload it manually and pass --from DIR."
    )


CYPHER_CHARS = re.compile(r"[\\'\"$`{}]")
CURLY = re.compile(r"[‘’“”]")


def inspect(raw_corpus: list[dict], raw_queries: list[dict]) -> dict:
    """Facts about the raw files that ingestion must survive (reported, never silently fixed)."""
    fields = collections.Counter()
    for rec in raw_corpus:
        for k in ("title", "author", "source", "published_at", "category", "url", "body"):
            if not str(rec.get(k) or "").strip():
                fields[f"missing_{k}"] += 1
    bad_dates = [r.get("published_at") for r in raw_corpus if not parse_published_at(r.get("published_at"))[1]]
    tokens = sorted(count_tokens(str(r.get("body") or "")) for r in raw_corpus)
    urls = collections.Counter(r.get("url") for r in raw_corpus)
    bodies = collections.Counter(r.get("body") for r in raw_corpus)
    return {
        "docs": len(raw_corpus),
        "queries": len(raw_queries),
        "question_types": dict(collections.Counter(q["question_type"] for q in raw_queries)),
        "evidence_per_query": dict(sorted(collections.Counter(len(q["evidence_list"]) for q in raw_queries).items())),
        "missing_fields": dict(fields),
        "unparseable_published_at": bad_dates[:10],
        "unparseable_published_at_count": len(bad_dates),
        "duplicate_urls": sum(c - 1 for c in urls.values() if c > 1),
        "duplicate_bodies": sum(c - 1 for c in bodies.values() if c > 1),
        "docs_with_non_ascii": sum(1 for r in raw_corpus if not str(r.get("body", "")).isascii()),
        "docs_with_curly_quotes": sum(1 for r in raw_corpus if CURLY.search(str(r.get("body", "")))),
        "docs_with_cypher_special_chars": sum(1 for r in raw_corpus if CYPHER_CHARS.search(str(r.get("body", "")))),
        "body_tokens": {"min": tokens[0], "median": tokens[len(tokens) // 2], "max": tokens[-1], "total": sum(tokens)},
        "sources": dict(collections.Counter(r.get("source") for r in raw_corpus).most_common(12)),
        "published_range": [
            min(str(r.get("published_at")) for r in raw_corpus),
            max(str(r.get("published_at")) for r in raw_corpus),
        ],
    }


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--from", dest="local", type=Path, default=None)
    args = ap.parse_args()
    s = get_settings()
    s.data_dir.mkdir(parents=True, exist_ok=True)
    for name in OFFICIAL_SHA256:
        origin = fetch(name, s.data_dir / name, args.local)
        size = (s.data_dir / name).stat().st_size
        assert size == OFFICIAL_SIZES[name], f"{name}: size {size}"
        print(f"{name}: sha256 OK ({origin})")
    (s.data_dir / "checksums.sha256").write_text(
        "".join(f"{OFFICIAL_SHA256[n]}  {n}\n" for n in sorted(OFFICIAL_SHA256)), encoding="utf-8"
    )
    raw_c = json.loads((s.data_dir / "corpus.json").read_text(encoding="utf-8"))
    raw_q = json.loads((s.data_dir / "MultiHopRAG.json").read_text(encoding="utf-8"))
    report = inspect(raw_c, raw_q)
    corpus, gold = load_corpus(), load_gold()
    assert len(raw_c) == EXPECTED_DOCS and len(gold) == EXPECTED_QUERIES, (len(raw_c), len(gold))
    assert set(report["question_types"]) == set(QUESTION_TYPES), report["question_types"]
    report["articles_after_dedupe"] = len(corpus)
    report["splits"] = write_splits(gold)
    s.artifacts_dir.mkdir(parents=True, exist_ok=True)
    (s.artifacts_dir / "dataset_report.json").write_text(json.dumps(report, indent=2), encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
