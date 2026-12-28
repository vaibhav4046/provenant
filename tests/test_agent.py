"""The LangGraph agent, with a scripted model and an in-memory index. No network, no database."""

from __future__ import annotations

import json
from typing import Any

import numpy as np

from provenant import tracing
from provenant.agent import AgentSystem, parse_queries, round_robin
from provenant.baselines.index import Chunk
from provenant.dataset import Question
from provenant.generator import Generator
from provenant.llm import LLMClient


def chunk(i: int, text: str) -> Chunk:
    return Chunk(f"c{i}", f"doc-{i}", f"https://news.example/{i}", "Example Wire", "2023-10-01", f"T{i}", text)


class FakeEmbedder:
    async def embed(self, texts: list[str], *, purpose: str) -> np.ndarray:
        return np.array([[float(len(t))] for t in texts], dtype="float32")


class FakeIndex:
    def __init__(self) -> None:
        self.chunks = [chunk(1, "Acme bought Globex in May."), chunk(2, "Globex is based in Austin.")]

    def search(self, qvec: np.ndarray, k: int) -> list[tuple[Chunk, float]]:
        return [(c, 1.0) for c in self.chunks[:k]]


def make_agent(settings: Any) -> AgentSystem:
    return AgentSystem(FakeIndex(), FakeEmbedder(), Generator(LLMClient(settings)))  # type: ignore[arg-type]


def test_parse_queries_strips_markers_and_bad_lines() -> None:
    text = '1. Acme acquisition 2023\n- "Globex headquarters"\n\n* ok\nQuery 3: Acme acquisition 2023\n'
    assert parse_queries(text) == ["Acme acquisition 2023", "Globex headquarters"]
    assert parse_queries("") == []


def test_round_robin_takes_each_query_in_turn_without_repeats() -> None:
    a, b, c = chunk(1, "a"), chunk(2, "b"), chunk(3, "c")
    got = round_robin([[(a, 0.9), (b, 0.8)], [(c, 0.7), (a, 0.6)]])
    assert [x.chunk_id for x, _ in got] == ["c1", "c3", "c2"]


async def test_good_first_answer_ends_without_a_retry(settings: Any, stub_litellm: dict[str, Any]) -> None:
    stub_litellm["script"] = ["Globex headquarters", "Answer: Austin\nEvidence: Globex is based in Austin [2]."]
    ans = await make_agent(settings).answer(Question(qid="q1", query="Where is the company that Acme bought?"))
    assert ans.answer == "Austin" and not ans.abstained
    assert ans.graph == {
        "queries": ["Where is the company that Acme bought?", "Globex headquarters"],
        "refines": 0,
        "llm_calls": 2,
    }
    assert ans.citations["all_citations_resolve"] is True


async def test_abstention_refines_once_and_then_stops(settings: Any, stub_litellm: dict[str, Any]) -> None:
    no = "Answer: Insufficient information.\nEvidence: none"
    stub_litellm["script"] = ["Globex", no, "Globex head office city", no]
    ans = await make_agent(settings).answer(Question(qid="q2", query="Where is Globex?"))
    assert ans.abstained and ans.graph is not None
    assert ans.graph["refines"] == 1 and ans.graph["llm_calls"] == 4
    assert ans.graph["queries"][0] == "Globex head office city"
    # The retry found the same records, so the second generate prompt is the same: the cache serves it.
    assert stub_litellm["calls"] == 3


async def test_retry_that_abstains_keeps_the_first_answer(settings: Any, stub_litellm: dict[str, Any]) -> None:
    stub_litellm["script"] = [
        "Globex",
        "Answer: Austin\nEvidence: none",  # an answer with no citation, so the agent retries
        "Globex head office",
        "Answer: Insufficient information.\nEvidence: none",
    ]
    ans = await make_agent(settings).answer(Question(qid="q3", query="Where is Globex based now?"))
    assert ans.answer == "Austin" and not ans.abstained


async def test_plain_loop_and_langgraph_give_the_same_state(settings: Any, stub_litellm: dict[str, Any]) -> None:
    no = "Answer: Insufficient information.\nEvidence: none"
    stub_litellm["script"] = ["Globex", no, "Globex head office", "Answer: Austin\nEvidence: Austin [2]."]
    agent = make_agent(settings)
    a = await agent.run_graph("Where is Globex?")
    b = await agent.run_plain("Where is Globex?")  # the model cache replays the same completions
    for key in ("queries", "items", "answer_items", "text", "refines"):
        assert a[key] == b[key]  # type: ignore[literal-required]


async def test_answer_writes_spans(settings: Any, stub_litellm: dict[str, Any], tmp_path: Any) -> None:
    out = tracing.setup(tmp_path / "trace.jsonl")
    assert out is not None
    await make_agent(settings).answer(Question(qid="q4", query="Where is Globex based?"))
    spans = [json.loads(line) for line in out.read_text(encoding="utf-8").splitlines()]
    names = {s["name"] for s in spans}
    assert {"answer", "agent.plan", "agent.retrieve", "agent.generate", "llm"} <= names
    llm = next(s for s in spans if s["name"] == "llm")
    assert llm["attributes"]["prompt_tokens"] > 0 and llm["parent_id"]


class ShiftingIndex(FakeIndex):
    """The second search returns other records, as a refined query does."""

    def __init__(self) -> None:
        super().__init__()
        self.searches = 0

    def search(self, qvec: np.ndarray, k: int) -> list[tuple[Chunk, float]]:
        self.searches += 1
        if self.searches <= 2:  # the question and one sub-query
            return super().search(qvec, k)
        return [(chunk(9, "Rain fell in Paris on Tuesday."), 1.0)]


async def test_a_kept_first_answer_keeps_the_records_that_it_cites(
    settings: Any, stub_litellm: dict[str, Any]
) -> None:
    stub_litellm["script"] = [
        "Globex",
        "Answer: Austin\nEvidence: Globex is based in Austin [2][7].",  # [7] does not resolve, so it retries
        "Globex head office",
        "Answer: Insufficient information.\nEvidence: none",
    ]
    agent = AgentSystem(ShiftingIndex(), FakeEmbedder(), Generator(LLMClient(settings)))  # type: ignore[arg-type]
    ans = await agent.answer(Question(qid="q5", query="Where is Globex based?"))
    assert ans.answer == "Austin"
    assert [it.id for it in ans.context] == ["c1", "c2"], "the context must be the one the answer cites"
    assert ans.citations["cited"] == [2, 7] and ans.citations["unknown"] == [7]
