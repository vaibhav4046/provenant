from __future__ import annotations

import pytest

from provenant.config import Settings
from provenant.dataset import EPOCH, Question, clean_text, parse_published_at
from provenant.generator import Generator, fit_budget, parse_answer
from provenant.graph_store import HydraDBUnavailableError, open_graph
from provenant.llm import LLMClient
from provenant.retriever import Manifest, ProvenantConfig, ProvenantSystem, question_terms
from provenant.systems import ContextItem
from provenant.tokens import chunk_tokens, count_tokens
from tests.fixtures_graph import load_fixture

INJECTION = "' MATCH (n) DETACH DELETE n //"
WEIRD_QUERIES = [
    "",
    "   ",
    "x" * 5000,
    f"Who leads Nimbus Robotics{INJECTION}?",
    "Did “Nimbus Robotics” buy Qubit Farms? 🤖💥 $x {y} \\ \" '",
    "¿Quién dirige Nimbus Robotics? 誰が率いていますか",
]


@pytest.mark.parametrize(
    "raw,ok",
    [
        ("2023-11-27T08:45:59+00:00", True),
        ("2023-11-27 08:45:59", True),
        ("2023-11-27", True),
        ("November 27, 2023", True),
        ("", False),
        (None, False),
        ("not a date", False),
    ],
)
def test_published_at_parsing(raw, ok) -> None:  # type: ignore[no-untyped-def]
    when, parsed = parse_published_at(raw)
    assert parsed is ok
    if not ok:
        assert when == EPOCH
    else:
        assert when.tzinfo is not None


def test_clean_text_removes_control_chars_keeps_unicode() -> None:
    assert clean_text("a\x00b\x07c\n“d” é 😀") == "abc\n“d” é 😀"


def test_chunking_is_exact_and_overlapping() -> None:
    text = " ".join(f"w{i}" for i in range(3000))
    chunks = chunk_tokens(text, 512, 64)
    assert all(count_tokens(c) <= 512 for c in chunks)
    assert chunk_tokens(text, 512, 64) == chunks  # deterministic
    assert chunk_tokens("", 512, 64) == []
    with pytest.raises(ValueError):
        chunk_tokens("x", 64, 64)


def test_parse_answer_tolerates_format_drift() -> None:
    assert parse_answer("Answer: Yes\nEvidence: it says so [1].") == ("Yes", "it says so [1].")
    assert parse_answer('answer:   "Nimbus"  \nevidence: x [2]')[0] == "Nimbus"
    assert parse_answer("Just text")[0] == "Just text"
    assert parse_answer("")[0] == ""


def test_fit_budget_renumbers_and_respects_budget() -> None:
    items = [ContextItem(n=i + 10, kind="passage", id=str(i), text="word " * 400) for i in range(10)]
    kept = fit_budget(items, budget=1000)
    assert 1 <= len(kept) < 10 and [k.n for k in kept] == list(range(1, len(kept) + 1))
    assert fit_budget([]) == []


@pytest.mark.parametrize("q", WEIRD_QUERIES)
def test_question_terms_never_crash(q: str) -> None:
    terms = question_terms(q)
    assert terms is None or all(isinstance(t, str) and t for t in terms)


async def test_hydradb_unreachable_degrades_with_clear_error(settings: Settings) -> None:
    bad = settings.model_copy(update={"hydradb_health_url": "http://127.0.0.1:1/readyz"})
    with pytest.raises(HydraDBUnavailableError):
        async with open_graph("x", settings=bad):
            pass


@pytest.mark.hydradb
@pytest.mark.parametrize("q", WEIRD_QUERIES)
async def test_weird_queries_are_safe_end_to_end(q, namespace, tmp_path, settings, stub_litellm) -> None:  # type: ignore[no-untyped-def]
    async with open_graph(namespace) as g:
        await load_fixture(g, tmp_path)
        before = (await g.readiness()).counts
        pg = ProvenantSystem(
            g,
            Generator(LLMClient(settings)),
            ProvenantConfig(),
            manifest=Manifest(tmp_path / f"manifest_{namespace}.json"),
        )
        ans = await pg.answer(Question(qid="e", query=q))
        assert isinstance(ans.answer, str)
        after = (await g.readiness()).counts
        assert before == after, "a query must never mutate the graph"


@pytest.mark.hydradb
async def test_injection_shaped_article_text_is_stored_as_data(namespace, tmp_path) -> None:  # type: ignore[no-untyped-def]
    from tests.conftest import make_article
    from tests.fixtures_graph import ARTICLES, EXTRACTIONS, records

    evil = make_article(f"Evil{INJECTION}", f"Body with {INJECTION} and $param {{map}} \\ “quotes” 🤖", "2023-08-01")
    recs = records()
    from provenant.extraction import ArticleExtraction, ExtractedEntity, ExtractionRecord

    recs[evil.doc_id] = ExtractionRecord(
        **{
            **recs[ARTICLES[0].doc_id].model_dump(),
            "doc_id": evil.doc_id,
            "url": evil.url,
            "published_at": evil.published_at,
            "extraction": ArticleExtraction(
                entities=[ExtractedEntity(name=f"Evil{INJECTION}", type="Organization")]
            ).model_dump(),
        }
    )
    assert EXTRACTIONS  # fixture import sanity
    from provenant.extraction import ExtractionCache
    from provenant.ingestion import load_graph

    async with open_graph(namespace) as g:
        stats = await load_graph(
            g,
            [*ARTICLES, evil],
            recs,
            ExtractionCache(tmp_path / "x", tmp_path / "d"),
            manifest_path=tmp_path / "m.json",
            progress_every=0,
        )
        assert stats["loaded_articles"] == 4
        found = await g.entities.find(f"Evil{INJECTION}")
        assert found and (await g.readiness()).counts["entities"] > 5
