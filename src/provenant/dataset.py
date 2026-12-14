"""MultiHop-RAG loader: checksum-verified, chronologically sorted, stratified splits.

Two kinds of objects come out of here, on purpose:
  * `Question`  - only the question text and id. This is all an answering system ever sees.
  * `GoldRecord` - answer + evidence. Only the evaluator touches it.
Keeping them as different types makes "no gold leakage" checkable by a test.
"""

from __future__ import annotations

import hashlib
import json
import random
import unicodedata
from collections import defaultdict
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

from .config import SEED, get_settings

# Official LFS pointers in github.com/yixuantt/MultiHop-RAG (commit 3dd4d4e, dataset/*.json) and the
# HF dataset yixuantt/MultiHopRAG@71ac0d0 pin these exact bytes.
OFFICIAL_SHA256 = {
    "corpus.json": "20b61b5ab84de84a927420c5d265b7ec8d859ae49980699958a787ade9e4d28f",
    "MultiHopRAG.json": "03cfb4926461f868684903aadc8024447bdda5bb3f6804741424cce338515bff",
}
OFFICIAL_SIZES = {"corpus.json": 6785567, "MultiHopRAG.json": 5171312}
EXPECTED_DOCS = 609
EXPECTED_QUERIES = 2556
QUESTION_TYPES = ("inference_query", "comparison_query", "temporal_query", "null_query")
QuestionType = Literal["inference_query", "comparison_query", "temporal_query", "null_query"]
NULL_ANSWER = "Insufficient information."
EPOCH = datetime(1970, 1, 1, tzinfo=UTC)


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1 << 20), b""):
            h.update(block)
    return h.hexdigest()


def parse_published_at(raw: str | None) -> tuple[datetime, bool]:
    """Parse a timestamp; returns (utc datetime, ok). Bad or missing dates sort first at the epoch, flagged."""
    if not raw or not str(raw).strip():
        return EPOCH, False
    text = str(raw).strip().replace("Z", "+00:00")
    for candidate in (text, text.replace(" ", "T", 1)):
        try:
            dt = datetime.fromisoformat(candidate)
            return (dt if dt.tzinfo else dt.replace(tzinfo=UTC)).astimezone(UTC), True
        except ValueError:
            continue
    for fmt in ("%Y-%m-%d", "%B %d, %Y", "%d %B %Y", "%Y/%m/%d"):
        try:
            return datetime.strptime(text, fmt).replace(tzinfo=UTC), True
        except ValueError:
            continue
    return EPOCH, False


def clean_text(text: str) -> str:
    """Transport-safe text: NFC, no NUL/control chars except newline/tab. Raw text is kept separately."""
    text = unicodedata.normalize("NFC", text)
    return "".join(ch for ch in text if ch in "\n\t" or unicodedata.category(ch)[0] != "C")


class Article(BaseModel):
    model_config = ConfigDict(frozen=True)

    doc_id: str
    url: str
    title: str
    source: str
    author: str
    category: str
    published_at: datetime
    published_at_ok: bool
    body: str = Field(description="cleaned text used for indexing")
    raw_body_sha256: str = Field(description="hash of the untouched body, for provenance")

    @property
    def text(self) -> str:
        """What every system indexes: identical header + body for all three systems."""
        day = self.published_at.date().isoformat()
        return f"Title: {self.title}\nSource: {self.source}\nPublished: {day}\n\n{self.body}"


class Question(BaseModel):
    """What an answering system receives. Deliberately has no answer and no evidence."""

    model_config = ConfigDict(frozen=True)
    qid: str
    query: str


class Evidence(BaseModel):
    model_config = ConfigDict(frozen=True, extra="ignore")
    url: str = ""
    title: str = ""
    source: str = ""
    published_at: str = ""
    fact: str = ""


class GoldRecord(BaseModel):
    model_config = ConfigDict(frozen=True)
    qid: str
    query: str
    answer: str
    question_type: QuestionType
    evidence: tuple[Evidence, ...]

    @field_validator("answer")
    @classmethod
    def _strip(cls, v: str) -> str:
        return v.strip()

    def question(self) -> Question:
        return Question(qid=self.qid, query=self.query)


def doc_id_for(url: str) -> str:
    return "doc-" + hashlib.sha256(url.encode("utf-8")).hexdigest()[:16]


def _verify(path: Path, name: str, verify: bool) -> None:
    if not path.exists():
        raise FileNotFoundError(f"{path} missing; run `make data` (scripts/download_dataset.py)")
    if verify:
        digest = sha256_file(path)
        if digest != OFFICIAL_SHA256[name]:
            raise ValueError(f"{name}: sha256 {digest} != official {OFFICIAL_SHA256[name]}")


def load_corpus(path: Path | None = None, *, verify: bool = True) -> list[Article]:
    """Load and chronologically sort (published_at ASC, then url ASC) the corpus."""
    path = path or get_settings().data_dir / "corpus.json"
    _verify(path, "corpus.json", verify)
    raw = json.loads(path.read_text(encoding="utf-8"))
    articles: list[Article] = []
    seen: set[str] = set()
    for i, rec in enumerate(raw):
        url = str(rec.get("url") or "").strip() or f"urn:provenant:corpus-index:{i}"
        if url in seen:  # duplicate article: keep the first, deterministically
            continue
        seen.add(url)
        body_raw = str(rec.get("body") or "")
        when, ok = parse_published_at(rec.get("published_at"))
        articles.append(
            Article(
                doc_id=doc_id_for(url),
                url=url,
                title=clean_text(str(rec.get("title") or "")).strip() or "(untitled)",
                source=clean_text(str(rec.get("source") or "")).strip() or "(unknown source)",
                author=clean_text(str(rec.get("author") or "")).strip(),
                category=clean_text(str(rec.get("category") or "")).strip(),
                published_at=when,
                published_at_ok=ok,
                body=clean_text(body_raw),
                raw_body_sha256=hashlib.sha256(body_raw.encode("utf-8")).hexdigest(),
            )
        )
    articles.sort(key=lambda a: (a.published_at, a.url))
    return articles


def load_gold(path: Path | None = None, *, verify: bool = True) -> list[GoldRecord]:
    path = path or get_settings().data_dir / "MultiHopRAG.json"
    _verify(path, "MultiHopRAG.json", verify)
    raw = json.loads(path.read_text(encoding="utf-8"))
    return [
        GoldRecord(
            qid=f"q{i:04d}",
            query=str(rec["query"]),
            answer=str(rec["answer"]),
            question_type=rec["question_type"],
            evidence=tuple(Evidence(**e) for e in rec.get("evidence_list", [])),
        )
        for i, rec in enumerate(raw)
    ]


def make_splits(gold: list[GoldRecord], per_type: int = 50, seed: int = SEED) -> tuple[list[str], list[str]]:
    """Stratified dev slice (per_type per question_type) and the untouched remainder as test."""
    by_type: dict[str, list[str]] = defaultdict(list)
    for g in gold:
        by_type[g.question_type].append(g.qid)
    rng = random.Random(seed)
    dev: list[str] = []
    for qt in QUESTION_TYPES:
        ids = sorted(by_type[qt])
        if len(ids) < per_type:
            raise ValueError(f"only {len(ids)} {qt} queries, need {per_type}")
        dev.extend(sorted(rng.sample(ids, per_type)))
    dev_set = set(dev)
    test = [g.qid for g in gold if g.qid not in dev_set]
    return sorted(dev), test


def write_splits(gold: list[GoldRecord], out_dir: Path | None = None) -> dict[str, int]:
    out_dir = out_dir or get_settings().splits_dir
    out_dir.mkdir(parents=True, exist_ok=True)
    dev, test = make_splits(gold)
    (out_dir / "dev_200.json").write_text(json.dumps({"seed": SEED, "qids": dev}, indent=1), encoding="utf-8")
    (out_dir / f"test_{len(test)}.json").write_text(
        json.dumps({"seed": SEED, "qids": test}, indent=1), encoding="utf-8"
    )
    return {"dev": len(dev), "test": len(test)}


def load_split(name: str, gold: list[GoldRecord]) -> list[GoldRecord]:
    """name: dev_200 | test_2356 | all_2556."""
    if name.startswith("all"):
        return list(gold)
    path = get_settings().splits_dir / f"{name}.json"
    qids = set(json.loads(path.read_text(encoding="utf-8"))["qids"])
    return [g for g in gold if g.qid in qids]
