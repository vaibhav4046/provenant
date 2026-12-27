"""Chunk the corpus, embed it, and load it into pgvector. Then measure the HNSW index against exact search.

    docker run -d --name pv-postgres -e POSTGRES_USER=provenant -e POSTGRES_PASSWORD=provenant \
        -e POSTGRES_DB=provenant -p 127.0.0.1:5536:5432 pgvector/pgvector:pg16
    EMBEDDING_MODEL=local:BAAI/bge-base-en-v1.5 python scripts/pg_load.py
"""

from __future__ import annotations

import asyncio
import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from provenant.baselines.index import make_chunks  # noqa: E402
from provenant.config import ROOT, get_settings, seed_everything  # noqa: E402
from provenant.dataset import load_corpus, load_gold, load_split  # noqa: E402
from provenant.factory import PG_DSN_DEFAULT  # noqa: E402
from provenant.llm import Embedder  # noqa: E402
from provenant.pgindex import PgVectorIndex  # noqa: E402


async def main() -> int:
    seed_everything()
    s = get_settings()
    embedder = Embedder(s)
    chunks = make_chunks(load_corpus())
    t0 = time.perf_counter()
    vecs = await embedder.embed([c.text for c in chunks], purpose="index_embedding")
    embed_s = time.perf_counter() - t0
    index = PgVectorIndex(os.environ.get("PROVENANT_PG_DSN", PG_DSN_DEFAULT))
    index.build(chunks, vecs)

    # HNSW recall@20 against exact search on the 200 dev questions (never on the test split).
    queries = await embedder.embed([g.query for g in load_split("dev_200", load_gold())], purpose="query_embedding")
    hits, ms = 0, {True: 0.0, False: 0.0}
    for q in queries:
        got: dict[bool, set[str]] = {}
        for exact in (True, False):
            index.exact = exact
            t0 = time.perf_counter()
            got[exact] = {c.chunk_id for c, _ in index.search(q, 20)}
            ms[exact] += (time.perf_counter() - t0) * 1000
        hits += len(got[True] & got[False])
    report = {
        "embedding_model": embedder.model,
        "chunks": len(chunks),
        "dim": int(vecs.shape[1]),
        "embed_seconds": round(embed_s, 1),
        "hnsw_recall_at_20": round(hits / (20 * len(queries)), 4),
        "exact_ms_mean": round(ms[True] / len(queries), 2),
        "hnsw_ms_mean": round(ms[False] / len(queries), 2),
        "queries": len(queries),
    }
    out = ROOT / "results" / "agent" / "pgvector.json"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(report, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(asyncio.run(main()))
