"""The contract every answering system implements, and the records it returns.

An AnsweringSystem receives a `Question` (id + text only) and returns a `SystemAnswer`.
It never sees a gold answer or gold evidence: those types are not importable from here.
"""

from __future__ import annotations

from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field

from .dataset import NULL_ANSWER, Question


class ContextItem(BaseModel):
    """One numbered thing put in front of the generator: a passage, a graph fact, or an entity."""

    model_config = ConfigDict(frozen=True)
    n: int
    kind: str
    id: str
    text: str
    doc_id: str | None = None
    url: str | None = None
    published_at: str | None = None
    source: str | None = None
    score: float | None = None


class Usage(BaseModel):
    prompt_tokens: int = 0
    completion_tokens: int = 0
    usd: float = 0.0
    cached: bool = False
    lane: str | None = None  # the LLM lane that actually served the call (after any failover)


class SystemAnswer(BaseModel):
    qid: str
    system: str
    answer: str = Field(description="short answer used for scoring")
    response: str = Field(description="full generator output, citations included")
    abstained: bool
    abstain_reason: str | None = None
    context: list[ContextItem]
    retrieved_doc_ids: list[str] = Field(description="distinct articles in rank order")
    citations: dict[str, Any] = Field(default_factory=dict, description="selfgraph.check_citations report")
    answerability: dict[str, Any] | None = None
    graph: dict[str, Any] | None = None
    retrieval_ms: float
    generation_ms: float
    usage: Usage
    error: str | None = None
    llm_lane: str | None = Field(None, description="provider lane that served this answer (see lanes.py)")

    @property
    def latency_ms(self) -> float:
        return self.retrieval_ms + self.generation_ms


@runtime_checkable
class AnsweringSystem(Protocol):
    name: str

    async def answer(self, question: Question) -> SystemAnswer: ...

    def generation_contract(self) -> dict[str, Any]: ...


def empty_question_answer(question: Question, system: str) -> SystemAnswer | None:
    """Shared guard (same for every system): a blank question is abstained on, with no retrieval and $0."""
    if question.query.strip():
        return None
    return SystemAnswer(
        qid=question.qid,
        system=system,
        answer=NULL_ANSWER,
        response=f"Answer: {NULL_ANSWER}",
        abstained=True,
        abstain_reason="empty_question",
        context=[],
        retrieved_doc_ids=[],
        citations={"ok": True, "skipped": "abstained"},
        retrieval_ms=0.0,
        generation_ms=0.0,
        usage=Usage(),
    )
