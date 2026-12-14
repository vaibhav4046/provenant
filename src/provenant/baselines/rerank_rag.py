"""Baseline 2 (strong): dense top-20, cross-encoder rerank, keep top-6, generate.

The cross-encoder runs locally (sentence-transformers CrossEncoder, default BAAI/bge-reranker-base,
~1.1 GB fp32, fits CPU RAM or a 6 GB GPU). It costs $0 per query; its latency is measured and reported.
"""

from __future__ import annotations

import asyncio
import threading
import time
from typing import Any

from ..dataset import Question
from ..generator import Generator, citation_report, fit_budget, is_abstention, parse_answer
from ..llm import Embedder
from ..systems import SystemAnswer, Usage, empty_question_answer
from .index import VectorIndex
from .vector_rag import chunk_items, distinct_docs

CANDIDATES = 20
TOP_K = 6


class CrossEncoderReranker:
    def __init__(self, model_name: str) -> None:
        from sentence_transformers import CrossEncoder

        self.model_name = model_name
        self._model = CrossEncoder(model_name, max_length=512)
        self._lock = threading.Lock()

    def score(self, query: str, texts: list[str]) -> list[float]:
        with self._lock:
            return [float(s) for s in self._model.predict([(query, t) for t in texts], show_progress_bar=False)]


class RerankRAG:
    name = "vector_rerank_rag"

    def __init__(
        self,
        index: VectorIndex,
        embedder: Embedder,
        generator: Generator,
        reranker: Any,
        candidates: int = CANDIDATES,
        k: int = TOP_K,
    ) -> None:
        self.index, self.embedder, self.generator, self.reranker = index, embedder, generator, reranker
        self.candidates, self.k = candidates, k

    def generation_contract(self) -> dict[str, Any]:
        return self.generator.contract()

    async def answer(self, question: Question) -> SystemAnswer:
        if (blank := empty_question_answer(question, self.name)) is not None:
            return blank
        t0 = time.perf_counter()
        qv = await self.embedder.embed([question.query], purpose="query_embedding")
        hits = self.index.search(qv[0], self.candidates)
        scores = await asyncio.to_thread(self.reranker.score, question.query, [c.text for c, _ in hits])
        order = sorted(range(len(hits)), key=lambda i: (-scores[i], i))[: self.k]
        items = fit_budget(chunk_items([(hits[i][0], scores[i]) for i in order]))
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
