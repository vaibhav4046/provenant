"""Gate 1 on the real files (skipped until `make data` has run)."""

from __future__ import annotations

import json

import pytest

from provenant.config import get_settings
from provenant.dataset import (
    EXPECTED_DOCS,
    EXPECTED_QUERIES,
    OFFICIAL_SHA256,
    QUESTION_TYPES,
    load_corpus,
    load_gold,
    make_splits,
    sha256_file,
)

pytestmark = pytest.mark.dataset


def test_checksums_match_official() -> None:
    d = get_settings().data_dir
    for name, digest in OFFICIAL_SHA256.items():
        assert sha256_file(d / name) == digest


def test_counts_and_types() -> None:
    corpus, gold = load_corpus(), load_gold()
    assert len(corpus) == EXPECTED_DOCS and len(gold) == EXPECTED_QUERIES
    assert {g.question_type for g in gold} == set(QUESTION_TYPES)
    assert all(g.evidence for g in gold if g.question_type != "null_query")


def test_chronological_order_is_total_and_stable() -> None:
    corpus = load_corpus()
    keys = [(a.published_at, a.url) for a in corpus]
    assert keys == sorted(keys) and len(set(a.url for a in corpus)) == len(corpus)
    assert [a.doc_id for a in load_corpus()] == [a.doc_id for a in corpus]


def test_committed_splits_match_regeneration() -> None:
    gold = load_gold()
    dev, test = make_splits(gold)
    s = get_settings().splits_dir
    assert json.loads((s / "dev_200.json").read_text())["qids"] == dev
    assert json.loads((s / "test_2356.json").read_text())["qids"] == test
    assert len(dev) == 200 and len(test) == 2356 and not set(dev) & set(test)


@pytest.mark.dataset
async def test_spacy_extractor_caps_long_list_articles_instead_of_dead_lettering() -> None:
    """A list-style article naming hundreds of entities keeps the most-mentioned ones within the schema cap."""
    from provenant.extraction import ArticleExtraction, SpacyExtractor

    articles = load_corpus()
    longest = max(articles, key=lambda a: len(a.body))
    ext, _ = await SpacyExtractor().extract(longest)
    assert 0 < len(ext.entities) <= ArticleExtraction.model_fields["entities"].metadata[0].max_length
    ArticleExtraction.model_validate(ext.model_dump())  # still valid against the schema
