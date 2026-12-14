"""Baseline 1: fair dense RAG. Embed the question, take the top-6 chunks, generate."""

from __future__ import annotations

import time
from typing import Any

from ..dataset import Question
from ..generator import Generator, citation_report, fit_budget, is_abstention, parse_answer
from ..llm import Embedder
from ..systems import ContextItem, SystemAnswer, Usage, empty_question_answer
from .index import Chunk, VectorIndex

TOP_K = 6


def chunk_items(hits: list[tuple[Chunk, float]]) -> list[ContextItem]:
    return [
        ContextItem(
            n=i,
            kind="passage",
            id=c.chunk_id,
            text=c.text,
            doc_id=c.doc_id,
            url=c.url,
            published_at=c.published_at,
            source=c.source,
            score=round(s, 6),
        )
        for i, (c, s) in enumerate(hits, 1)
    ]


def distinct_docs(items: list[ContextItem]) -> list[str]:
    return list(dict.fromkeys(it.doc_id for it in items if it.doc_id))


class VectorRAG:
    name = "vector_rag"

    def __init__(self, index: VectorIndex, embedder: Embedder, generator: Generator, k: int = TOP_K) -> None:
        self.index, self.embedder, self.generator, self.k = index, embedder, generator, k

    def generation_contract(self) -> dict[str, Any]:
        return self.generator.contract()

    async def _retrieve(self, query: str) -> list[ContextItem]:
        qv = await self.embedder.embed([query], purpose="query_embedding")
        return chunk_items(self.index.search(qv[0], self.k))

    async def answer(self, question: Question) -> SystemAnswer:
        if (blank := empty_question_answer(question, self.name)) is not None:
            return blank
        t0 = time.perf_counter()
        items = fit_budget(await self._retrieve(question.query))
        retrieval_ms = (time.perf_counter() - t0) * 1000
        comp, gen_ms = await self.generator.generate(question.query, items)
        short, evidence = parse_answer(comp.text)
        abstained = is_abstention(short)
        return SystemAnswer(
            qid=question.qid,
            system=self.name,
            answer=short,
            response=comp.text,
            abstained=abstained,
            abstain_reason="generator" if abstained else None,
            context=items,
            retrieved_doc_ids=distinct_docs(items),
            citations=citation_report(evidence, items, abstained),
            retrieval_ms=retrieval_ms,
            generation_ms=gen_ms,
            usage=Usage(
                prompt_tokens=comp.prompt_tokens,
                completion_tokens=comp.completion_tokens,
                usd=self.generator.client.price.cost(comp.prompt_tokens, comp.completion_tokens),
                cached=comp.cached,
                lane=comp.lane or None,
            ),
        )
