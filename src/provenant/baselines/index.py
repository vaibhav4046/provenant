"""Shared dense index for both vector baselines: 512-token chunks, 64 overlap, L2-normalised, FAISS IndexFlatIP."""

from __future__ import annotations

import json
from dataclasses import dataclass
from pathlib import Path

import faiss
import numpy as np

from ..dataset import Article
from ..llm import Embedder
from ..tokens import chunk_tokens

CHUNK_TOKENS = 512
CHUNK_OVERLAP = 64


@dataclass(frozen=True)
class Chunk:
    chunk_id: str
    doc_id: str
    url: str
    source: str
    published_at: str
    title: str
    text: str


def make_chunks(articles: list[Article]) -> list[Chunk]:
    out: list[Chunk] = []
    for a in sorted(articles, key=lambda x: (x.published_at, x.url)):
        for i, text in enumerate(chunk_tokens(a.text, CHUNK_TOKENS, CHUNK_OVERLAP)):
            out.append(Chunk(f"{a.doc_id}#c{i}", a.doc_id, a.url, a.source, a.published_at.isoformat(), a.title, text))
    return out


class VectorIndex:
    def __init__(self, chunks: list[Chunk], index: faiss.Index) -> None:
        self.chunks = chunks
        self.index = index

    @classmethod
    async def build(cls, articles: list[Article], embedder: Embedder, out_dir: Path) -> VectorIndex:
        chunks = make_chunks(articles)
        vecs = await embedder.embed([c.text for c in chunks], purpose="index_embedding")
        index = faiss.IndexFlatIP(vecs.shape[1])
        index.add(vecs)
        out_dir.mkdir(parents=True, exist_ok=True)
        faiss.write_index(index, str(out_dir / "faiss_index.bin"))
        with (out_dir / "chunks.jsonl").open("w", encoding="utf-8") as f:
            for c in chunks:
                f.write(json.dumps(c.__dict__, ensure_ascii=False) + "\n")
        (out_dir / "faiss_meta.json").write_text(
            json.dumps(
                {
                    "embedding_model": embedder.model,
                    "dim": int(vecs.shape[1]),
                    "chunks": len(chunks),
                    "chunk_tokens": CHUNK_TOKENS,
                    "overlap": CHUNK_OVERLAP,
                },
                indent=1,
            ),
            encoding="utf-8",
        )
        return cls(chunks, index)

    @classmethod
    def load(cls, out_dir: Path) -> VectorIndex:
        path = out_dir / "faiss_index.bin"
        if not path.exists():
            raise FileNotFoundError(f"{path} missing; run `make ingest`")
        chunks = [
            Chunk(**json.loads(line)) for line in (out_dir / "chunks.jsonl").read_text(encoding="utf-8").splitlines()
        ]
        return cls(chunks, faiss.read_index(str(path)))

    def search(self, qvec: np.ndarray, k: int) -> list[tuple[Chunk, float]]:
        scores, ids = self.index.search(qvec.reshape(1, -1).astype("float32"), k)
        return [(self.chunks[int(i)], float(s)) for i, s in zip(ids[0], scores[0], strict=True) if i >= 0]
