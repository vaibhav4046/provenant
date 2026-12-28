"""Ask a list of questions over a folder of your own notes and get one report with sources.

It is the same agent as in the benchmark, over an in-memory index: no database. A long list is safe to stop:
each finished answer is saved at once, and the next run asks only what is left. A changed note, model or
prompt makes the saved answers stale, and they are asked again.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections.abc import Callable
from pathlib import Path
from typing import Any

import numpy as np

from .baselines.index import Chunk
from .dataset import Question
from .llm import Embedder
from .systems import AnsweringSystem, SystemAnswer
from .tokens import chunk_tokens

SUFFIXES = {".md", ".txt"}
MAX_FILE_BYTES = 2_000_000
CHUNK_TOKENS, CHUNK_OVERLAP = 256, 32
_DATE = re.compile(r"^(\d{4}-\d{2}-\d{2})")


def load_notes(folder: Path) -> list[Chunk]:
    """Text and Markdown files below `folder`. Hidden files, links that leave the folder and huge files are skipped."""
    root = folder.resolve()
    if not root.is_dir():
        raise ValueError(f"{folder} is not a folder")
    chunks: list[Chunk] = []
    for path in sorted(root.rglob("*")):
        rel = path.relative_to(root)
        if path.suffix.lower() not in SUFFIXES or any(part.startswith(".") for part in rel.parts):
            continue
        if not path.is_file() or not path.resolve().is_relative_to(root) or path.stat().st_size > MAX_FILE_BYTES:
            continue
        name = rel.as_posix()
        doc_id = "note-" + hashlib.sha256(name.encode()).hexdigest()[:12]
        date = m.group(1) if (m := _DATE.match(path.name)) else ""  # not the file time: a copy changes it
        text = path.read_text(encoding="utf-8", errors="replace")
        for i, part in enumerate(chunk_tokens(f"File: {name}\n\n{text}", CHUNK_TOKENS, CHUNK_OVERLAP)):
            chunks.append(Chunk(f"{doc_id}#c{i}", doc_id, name, name, date, path.stem, part))
    return chunks


class MemoryIndex:
    """Exact inner-product search, with the same `search(qvec, k)` contract as the FAISS and pgvector indexes."""

    def __init__(self, chunks: list[Chunk], vectors: np.ndarray) -> None:
        if len(chunks) != len(vectors) or not chunks:
            raise ValueError("need one vector for each chunk, and at least one chunk")
        self.chunks, self.vectors = chunks, np.asarray(vectors, dtype="float32")

    @classmethod
    async def build(cls, chunks: list[Chunk], embedder: Embedder) -> MemoryIndex:
        if not chunks:
            raise ValueError("no .md or .txt notes found")
        return cls(chunks, await embedder.embed([c.text for c in chunks], purpose="index_embedding"))

    def search(self, qvec: np.ndarray, k: int) -> list[tuple[Chunk, float]]:
        scores = self.vectors @ np.asarray(qvec, dtype="float32").reshape(-1)
        return [(self.chunks[i], float(scores[i])) for i in np.argsort(-scores, kind="stable")[:k]]


def state_key(chunks: list[Chunk], system: AnsweringSystem, config: dict[str, Any]) -> str:
    """Changes when a note, the model, a prompt or a setting changes."""
    parts = [[c.chunk_id, c.text] for c in chunks], system.name, system.generation_contract(), config
    return hashlib.sha256(json.dumps(parts, sort_keys=True, default=str).encode()).hexdigest()[:16]


def _qid(question: str) -> str:
    return "n-" + hashlib.sha256(question.encode()).hexdigest()[:12]


async def answer_all(
    system: AnsweringSystem,
    questions: list[str],
    checkpoint: Path,
    key: str,
    progress: Callable[[int, int, bool], None] | None = None,
) -> list[SystemAnswer]:
    """One answer per question, in order. A failed question is kept in the result but not saved, so it runs again."""
    saved: dict[str, SystemAnswer] = {}
    if checkpoint.exists():
        for line in checkpoint.read_text(encoding="utf-8").splitlines():
            try:
                row = json.loads(line)
            except json.JSONDecodeError:  # the last line of a run that was killed
                continue
            if row.get("key") == key:
                saved[row["answer"]["qid"]] = SystemAnswer.model_validate(row["answer"])
    checkpoint.parent.mkdir(parents=True, exist_ok=True)
    out: list[SystemAnswer] = []
    for i, question in enumerate(questions, 1):
        qid = _qid(question)
        reused = qid in saved
        if not reused:
            try:
                saved[qid] = await system.answer(Question(qid=qid, query=question))
            except Exception as exc:  # noqa: BLE001 - one failed question must not lose the others
                out.append(_failed(qid, system.name, exc))
                if progress:
                    progress(i, len(questions), False)
                continue
            with checkpoint.open("a", encoding="utf-8") as f:
                f.write("\n" + json.dumps({"key": key, "answer": saved[qid].model_dump(mode="json")}))
        out.append(saved[qid])
        if progress:
            progress(i, len(questions), reused)
    return out


def _failed(qid: str, system: str, exc: Exception) -> SystemAnswer:
    from .systems import Usage

    return SystemAnswer(
        qid=qid, system=system, answer="", response="", abstained=False, context=[], retrieved_doc_ids=[],
        retrieval_ms=0.0, generation_ms=0.0, usage=Usage(), error=f"{type(exc).__name__}: {str(exc)[:300]}",
    )  # fmt: skip


def cited_files(answer: SystemAnswer) -> list[str]:
    numbers = set(answer.citations.get("cited", []))
    return list(dict.fromkeys(it.source for it in answer.context if it.n in numbers and it.source))


def status(answer: SystemAnswer) -> str:
    """What a reader must know before they trust the answer. A good citation does not prove a right answer."""
    if answer.error:
        return "FAILED: run again"
    if answer.abstained:
        return "NOT FOUND in the notes"
    if answer.citations.get("unknown"):
        return "CHECK: a citation points to no record"
    if not answer.citations.get("cited"):
        return "CHECK: no citation"
    if answer.citations.get("unsupported"):
        return "CHECK: the cited text may not support the sentence"
    return "cited"


def report(questions: list[str], answers: list[SystemAnswer]) -> str:
    counts: dict[str, int] = {}
    for a in answers:
        counts[status(a).split(":")[0]] = counts.get(status(a).split(":")[0], 0) + 1
    lines = [
        "# Brief",
        "",
        f"{len(answers)} questions. " + ", ".join(f"{n} {k}" for k, n in sorted(counts.items())) + ".",
        "A local model wrote these answers and it can be wrong. Open the source files before you act on one.",
    ]
    for i, (question, a) in enumerate(zip(questions, answers, strict=True), 1):
        lines += ["", f"## {i}. {question}", ""]
        if a.error:
            lines.append(f"**{status(a)}.** {a.error}")
            continue
        evidence = a.response.split("Evidence:", 1)[1].strip() if "Evidence:" in a.response else ""
        lines += [f"**{a.answer}**", "", f"Status: {status(a)}."]
        if files := cited_files(a):
            lines.append("Sources: " + ", ".join(f"`{f}`" for f in files) + ".")
            lines += ["", "> " + " ".join(evidence.split())]
        elif not a.abstained:  # no citation: name what was searched, and do not call it a source
            read = list(dict.fromkeys(it.source for it in a.context if it.source))
            lines.append("Not a source. The search read: " + ", ".join(f"`{f}`" for f in read) + ".")
    return "\n".join(lines) + "\n"
