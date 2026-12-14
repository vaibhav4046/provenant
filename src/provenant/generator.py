"""The ONE generator all three systems use, plus the LLM-free citation check.

Same prompt template, same model, temperature 0, same max_tokens, same context
token budget. The only thing that differs between systems is *which* numbered
context items they put in front of it. That is what the benchmark measures.
"""

from __future__ import annotations

import os
import re
from typing import Any

from selfgraph import check_citations

from .dataset import NULL_ANSWER
from .llm import Completion, LLMClient
from .systems import ContextItem
from .tokens import count_tokens

CONTEXT_TOKEN_BUDGET = 3200  # ~ 6 chunks x 512 tokens + headers, applied identically to every system

GEN_SYSTEM_V1 = f"""You are a meticulous corporate and risk intelligence analyst.
Answer the question using ONLY the numbered context records. Each record is cited as [n].
Rules:
- Line 1 must be: Answer: <the shortest complete answer: a name, Yes, No, or a short phrase>
- Line 2 must be: Evidence: <one or two sentences that support the answer, citing records like [2] or [1][4]>
- Cite only record numbers that appear in the context. Every evidence sentence needs a citation.
- Dates and sources in record headers are facts you may use for time and source questions.
- If the context does not contain enough information to answer, write exactly:
Answer: {NULL_ANSWER}
Evidence: none"""

# v2: the same format and citation rules. It tells the model to combine records and to read dates and sources from
# the headers, and it keeps the abstention for a question that the records do not address.
GEN_SYSTEM_V2 = f"""You are a meticulous corporate and risk intelligence analyst.
Answer the question using ONLY the numbered context records. Each record is cited as [n].
Rules:
- Line 1 must be: Answer: <the shortest complete answer: a name, Yes, No, or a short phrase>
- Line 2 must be: Evidence: <one or two sentences that support the answer, citing records like [2] or [1][4]>
- Cite only record numbers that appear in the context. Every evidence sentence needs a citation.
- Dates and sources in record headers are facts. Use them for before/after, which-source and same-or-different asks.
- Most questions need two or more records together. Combine them: answer when the records together support the answer.
- A Yes/No question gets Yes or No when the records address the claim, even in other words.
- A question that compares two reports gets an answer when each report appears in the records.
- Write the answer as the question asks for it (a name, a source, Yes or No), not a sentence.
- Only when no record addresses what the question asks, write exactly:
Answer: {NULL_ANSWER}
Evidence: none"""

GEN_SYSTEMS = {"v1": GEN_SYSTEM_V1, "v2": GEN_SYSTEM_V2}
GEN_PROMPT_VERSION = os.environ.get("PROVENANT_GEN_PROMPT", "v1")
GEN_SYSTEM = GEN_SYSTEMS[GEN_PROMPT_VERSION]

# Second look: one bounded revision when the first answer is an abstention. The same step for every system.
SECOND_LOOK = os.environ.get("PROVENANT_SECOND_LOOK", "0") == "1"
SECOND_LOOK_NOTE = (
    f"Your first answer was '{NULL_ANSWER}' Read the records one more time, all of them. "
    "Most questions need two or more records together. If the records address what the question asks, "
    "give the answer in the same two-line format with citations. "
    f"If no record addresses it, write 'Answer: {NULL_ANSWER}' and 'Evidence: none' again."
)

_ANSWER = re.compile(r"^\s*answer\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE)
_EVIDENCE = re.compile(r"^\s*evidence\s*:\s*(.+)$", re.IGNORECASE | re.MULTILINE | re.DOTALL)


def render_item(item: ContextItem) -> str:
    meta = []
    if item.source:
        meta.append(item.source)
    if item.published_at:
        meta.append(item.published_at[:10])
    head = f"[{item.n}] {item.kind.upper()}" + (f" ({', '.join(meta)})" if meta else "")
    return f"{head}: {item.text.strip()}"


def fit_budget(items: list[ContextItem], budget: int = CONTEXT_TOKEN_BUDGET) -> list[ContextItem]:
    """Keep items in rank order until the token budget is spent; renumber 1..n."""
    kept: list[ContextItem] = []
    used = 0
    for it in items:
        cost = count_tokens(render_item(it)) + 2
        if used + cost > budget and kept:
            break
        kept.append(it)
        used += cost
    return [it.model_copy(update={"n": i}) for i, it in enumerate(kept, 1)]


def build_messages(question: str, items: list[ContextItem]) -> list[dict[str, str]]:
    ctx = "\n\n".join(render_item(it) for it in items) or "(no context records)"
    return [
        {"role": "system", "content": GEN_SYSTEM},
        {"role": "user", "content": f"Context records:\n{ctx}\n\nQuestion: {question}"},
    ]


def second_look_messages(question: str, items: list[ContextItem], first_text: str) -> list[dict[str, str]]:
    """The first exchange plus one review turn. It adds no record and no hint about the right answer."""
    return [
        *build_messages(question, items),
        {"role": "assistant", "content": first_text},
        {"role": "user", "content": SECOND_LOOK_NOTE},
    ]


def parse_answer(text: str) -> tuple[str, str]:
    """(short answer, evidence text). Falls back to the first line when the format is not followed."""
    m = _ANSWER.search(text)
    short = m.group(1).strip() if m else (text.strip().splitlines() or [""])[0].strip()
    ev = _EVIDENCE.search(text)
    return short.strip().strip('"').strip(), (ev.group(1).strip() if ev else "")


def is_abstention(answer: str) -> bool:
    a = answer.casefold()
    return "insufficient information" in a or a.strip(" .") in {"unknown", "cannot be determined", "n/a"}


def citation_report(evidence_text: str, items: list[ContextItem], abstained: bool) -> dict[str, Any]:
    """selfgraph.check_citations over the exact records the generator saw. Same checker for every system."""
    if abstained:
        return {"ok": True, "unknown": [], "uncited": [], "unsupported": [], "skipped": "abstained"}
    ev: Any = [
        {
            "n": it.n,
            "kind": it.kind if it.kind in {"passage", "relation", "entity"} else "passage",
            "id": it.id,
            "text": it.text,
        }
        for it in items
    ]
    rep = check_citations(evidence_text or "(no evidence)", ev)
    out = rep.model_dump()
    cited = sorted({int(n) for n in re.findall(r"\[(\d+)\]", evidence_text)})
    out["cited"] = cited
    out["all_citations_resolve"] = not rep.unknown and bool(cited)
    return out


class Generator:
    def __init__(self, client: LLMClient) -> None:
        self.client = client

    def contract(self) -> dict[str, Any]:
        return {
            **self.client.generation_contract(),
            "context_token_budget": CONTEXT_TOKEN_BUDGET,
            "prompt_sha": _sha(GEN_SYSTEM),
            **({"second_look": _sha(SECOND_LOOK_NOTE)} if SECOND_LOOK else {}),
        }

    async def generate(self, question: str, items: list[ContextItem]) -> tuple[Completion, float]:
        # Latency is the model call itself (the successful attempt), so client-side rate-limit queueing on a small
        # provider tier is not counted as system latency. Same rule for every system.
        c = await self.client.complete(build_messages(question, items), purpose="generation")
        if (
            SECOND_LOOK
            and items
            and not c.text.startswith("__HOST_PENDING__")
            and is_abstention(parse_answer(c.text)[0])
        ):
            c2 = await self.client.complete(second_look_messages(question, items, c.text), purpose="generation")
            if not c2.text.startswith("__HOST_PENDING__"):
                keep = c2.text if not is_abstention(parse_answer(c2.text)[0]) else c.text
                c = Completion(
                    keep,
                    c.prompt_tokens + c2.prompt_tokens,
                    c.completion_tokens + c2.completion_tokens,
                    c.usd + c2.usd,
                    c.api_latency_ms + c2.api_latency_ms,
                    c.cached and c2.cached,
                    c.lane,
                )
        return c, c.api_latency_ms


def _sha(s: str) -> str:
    import hashlib

    return hashlib.sha256(s.encode()).hexdigest()[:12]
