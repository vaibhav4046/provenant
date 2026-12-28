"""The same question-answering job as the pipeline, as a LangGraph agent over pgvector.

    plan -> retrieve -> generate -> (abstained or bad citation, once) -> refine -> retrieve -> generate

It uses the SAME generator, prompt, model, context token budget and scorer as every other system.
The only differences are the extra search queries and the one bounded retry. The node functions are plain
async functions, and `run_plain` runs them without LangGraph, so the cost of the framework can be measured.
LangChain is not used: LLMClient already handles the model call, the cache and the token count.
"""

from __future__ import annotations

import re
import time
from typing import Any, TypedDict

from langgraph.graph import END, START, StateGraph

from . import prompts
from .baselines.index import Chunk
from .baselines.vector_rag import TOP_K, chunk_items, distinct_docs
from .dataset import Question
from .generator import Generator, citation_report, fit_budget, is_abstention, parse_answer, render_item
from .llm import Completion, Embedder
from .systems import ContextItem, SystemAnswer, Usage, empty_question_answer
from .tracing import tracer

MAX_SUBQUERIES = 3
MAX_REFINES = 1
PLAN_MAX_TOKENS = 128
_BULLET = re.compile(r"^\s*(?:[-*•]|\d+[.)]|query\s*\d*\s*:)\s*", re.IGNORECASE)


class AgentState(TypedDict):
    question: str
    queries: list[str]
    items: list[ContextItem]  # the records of the latest search
    text: str
    answer_items: list[ContextItem]  # the records that `text` was written from, so [n] resolves
    refines: int
    calls: list[Completion]
    retrieval_ms: float


def parse_queries(text: str, limit: int = MAX_SUBQUERIES) -> list[str]:
    """One query per line; bullets, numbers and quotes are removed. Bad model output gives an empty list."""
    out = (_BULLET.sub("", line).strip().strip("\"'").strip() for line in text.splitlines())
    return list(dict.fromkeys(q for q in out if 3 < len(q) <= 300))[:limit]


def round_robin(ranked: list[list[tuple[Chunk, float]]]) -> list[tuple[Chunk, float]]:
    """Rank 1 of each query, then rank 2 of each query. A chunk appears once."""
    seen: dict[str, tuple[Chunk, float]] = {}
    for rank in range(max((len(r) for r in ranked), default=0)):
        for hits in ranked:
            if rank < len(hits):
                seen.setdefault(hits[rank][0].chunk_id, hits[rank])
    return list(seen.values())


def _needs_retry(state: AgentState) -> bool:
    short, evidence = parse_answer(state["text"])
    if is_abstention(short):
        return True
    return not citation_report(evidence, state["items"], False)["all_citations_resolve"]


class AgentSystem:
    name = "langgraph_agent"

    def __init__(self, index: Any, embedder: Embedder, generator: Generator, k: int = TOP_K) -> None:
        self.index, self.embedder, self.generator, self.k = index, embedder, generator, k
        g = StateGraph(AgentState)
        for name in ("plan", "retrieve", "generate", "refine"):
            g.add_node(name, getattr(self, name))
        g.add_edge(START, "plan")
        g.add_edge("plan", "retrieve")
        g.add_edge("retrieve", "generate")
        g.add_conditional_edges("generate", self.route, {"refine": "refine", "end": END})
        g.add_edge("refine", "retrieve")
        self.graph = g.compile()

    def generation_contract(self) -> dict[str, Any]:
        return self.generator.contract()

    def config(self) -> dict[str, Any]:
        return {"k": self.k, "max_subqueries": MAX_SUBQUERIES, "max_refines": MAX_REFINES, "prompts": prompts.active()}

    async def _ask(self, prompt: str, user: str) -> Completion:
        return await self.generator.client.complete(
            [{"role": "system", "content": prompts.load(prompt)}, {"role": "user", "content": user}],
            purpose=prompt,
            max_tokens=PLAN_MAX_TOKENS,
        )

    async def plan(self, state: AgentState) -> dict[str, Any]:
        with tracer.start_as_current_span("agent.plan") as span:
            c = await self._ask("agent_plan", f"Question: {state['question']}")
            queries = list(dict.fromkeys([state["question"], *parse_queries(c.text)]))
            span.set_attribute("queries", len(queries))
            return {"queries": queries, "calls": [*state["calls"], c]}

    async def retrieve(self, state: AgentState) -> dict[str, Any]:
        with tracer.start_as_current_span("agent.retrieve") as span:
            t0 = time.perf_counter()
            vecs = await self.embedder.embed(state["queries"], purpose="query_embedding")
            merged = round_robin([self.index.search(v, self.k) for v in vecs])
            items = fit_budget(chunk_items(merged))  # the same token budget as every other system
            span.set_attribute("queries", len(state["queries"]))
            span.set_attribute("items", len(items))
            return {"items": items, "retrieval_ms": state["retrieval_ms"] + (time.perf_counter() - t0) * 1000}

    async def generate(self, state: AgentState) -> dict[str, Any]:
        with tracer.start_as_current_span("agent.generate") as span:
            c, _ = await self.generator.generate(state["question"], state["items"])
            short, _ = parse_answer(c.text)
            span.set_attribute("abstained", is_abstention(short))
            prev = state["text"]
            calls = [*state["calls"], c]
            # A retry that ends in an abstention does not replace a first answer that was not one.
            if prev and is_abstention(short) and not is_abstention(parse_answer(prev)[0]):
                return {"calls": calls}
            return {"text": c.text, "answer_items": state["items"], "calls": calls}

    async def refine(self, state: AgentState) -> dict[str, Any]:
        with tracer.start_as_current_span("agent.refine"):
            heads = "\n".join(render_item(it).split(": ", 1)[0] for it in state["items"])
            c = await self._ask("agent_refine", f"Question: {state['question']}\n\nRecords found:\n{heads}")
            new = parse_queries(c.text, 1)
            # The new query goes first, so its best hit gets into the context budget.
            queries = list(dict.fromkeys([*new, *state["queries"]]))
            return {"queries": queries, "refines": state["refines"] + 1, "calls": [*state["calls"], c]}

    def route(self, state: AgentState) -> str:
        return "refine" if state["refines"] < MAX_REFINES and _needs_retry(state) else "end"

    @staticmethod
    def start(question: str) -> AgentState:
        return {
            "question": question,
            "queries": [],
            "items": [],
            "text": "",
            "answer_items": [],
            "refines": 0,
            "calls": [],
            "retrieval_ms": 0.0,
        }

    async def run_graph(self, question: str) -> AgentState:
        return await self.graph.ainvoke(self.start(question))  # type: ignore[return-value]

    async def run_plain(self, question: str) -> AgentState:
        """The same loop without LangGraph. Used to test equivalence and to measure the framework's overhead."""
        state = self.start(question)
        state.update(await self.plan(state))  # type: ignore[typeddict-item]
        while True:
            state.update(await self.retrieve(state))  # type: ignore[typeddict-item]
            state.update(await self.generate(state))  # type: ignore[typeddict-item]
            if self.route(state) == "end":
                return state
            state.update(await self.refine(state))  # type: ignore[typeddict-item]

    async def answer(self, question: Question) -> SystemAnswer:
        if (blank := empty_question_answer(question, self.name)) is not None:
            return blank
        with tracer.start_as_current_span("answer", attributes={"system": self.name, "qid": question.qid}):
            state = await self.run_graph(question.query)
        short, evidence = parse_answer(state["text"])
        abstained = is_abstention(short)
        items, calls = state["answer_items"], state["calls"]
        pt, ct = sum(c.prompt_tokens for c in calls), sum(c.completion_tokens for c in calls)
        return SystemAnswer(
            qid=question.qid,
            system=self.name,
            answer=short,
            response=state["text"],
            abstained=abstained,
            abstain_reason="generator" if abstained else None,
            context=items,
            retrieved_doc_ids=distinct_docs(items),
            citations=citation_report(evidence, items, abstained),
            graph={"queries": state["queries"], "refines": state["refines"], "llm_calls": len(calls)},
            retrieval_ms=state["retrieval_ms"],
            generation_ms=sum(c.api_latency_ms for c in calls),
            usage=Usage(
                prompt_tokens=pt,
                completion_tokens=ct,
                usd=self.generator.client.price.cost(pt, ct),
                cached=all(c.cached for c in calls),
                lane=calls[-1].lane or None,
            ),
        )
