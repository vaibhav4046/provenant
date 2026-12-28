"""FastAPI service for the reranker.

    RERANKER_DIR=artifacts/reranker uvicorn provenant.rerank.service:app --port 8340

Without RERANKER_DIR/model it serves the public base model. /drift compares the last requests with the
training reference in RERANKER_DIR/reference.json.
With PROVENANT_PG_DSN set, /search retrieves from pgvector and reranks the hits.
"""

from __future__ import annotations

import json
import os
import threading
from collections import deque
from collections.abc import Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Annotated, Any

from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, Field

from ..baselines.index import Chunk
from ..config import get_settings
from ..pgindex import PgVectorIndex
from ..tracing import setup, tracer
from . import drift
from .model import BASE_MODEL, CrossEncoderScorer

WINDOW = 500
SEARCH_CANDIDATES = 20
DOCS_OFF: dict[str, Any] = {"docs_url": None, "redoc_url": None}  # JSON API only: no web screen to maintain
Passage = Annotated[str, Field(min_length=1, max_length=8000)]


class RerankRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    passages: list[Passage] = Field(min_length=1, max_length=50)
    top_k: int = Field(10, ge=1, le=50)


class SearchRequest(BaseModel):
    query: str = Field(min_length=1, max_length=2000)
    top_k: int = Field(5, ge=1, le=SEARCH_CANDIDATES)


class NotLoadedError(RuntimeError):
    """The search backend is up but has no data."""


def pg_search(dsn: str) -> Callable[[str], list[Chunk]]:
    """Query -> pgvector candidates. One connection per request, so a database restart heals by itself."""
    import psycopg
    from sentence_transformers import SentenceTransformer

    model = SentenceTransformer(get_settings().embedding_model.removeprefix("local:"))

    lock = threading.Lock()  # one tokenizer call at a time across request threads

    def search(query: str) -> list[Chunk]:
        with lock:
            vec = model.encode([query], normalize_embeddings=True, show_progress_bar=False)[0]
        index = PgVectorIndex(dsn)
        try:
            return [c for c, _ in index.search(vec, SEARCH_CANDIDATES)]
        except psycopg.errors.UndefinedTable as exc:
            raise NotLoadedError("the database holds no articles yet: run scripts/pg_load.py") from exc
        finally:
            index.close()

    return search


def create_app(
    scorer: Any = None,
    reference: dict[str, list[float]] | None = None,
    search: Callable[[str], list[Chunk]] | None = None,
) -> FastAPI:
    root = Path(os.environ.get("RERANKER_DIR", "artifacts/reranker"))
    state: dict[str, Any] = {"scorer": scorer, "reference": reference, "search": search}
    window: dict[str, deque[float]] = {"query_words": deque(maxlen=WINDOW), "top_score": deque(maxlen=WINDOW)}

    @asynccontextmanager
    async def lifespan(_app: FastAPI):  # type: ignore[no-untyped-def]
        setup()
        if state["scorer"] is None:
            local = root / "model"
            state["scorer"] = CrossEncoderScorer(local if local.exists() else BASE_MODEL)
        if state["reference"] is None and (root / "reference.json").exists():
            state["reference"] = json.loads((root / "reference.json").read_text(encoding="utf-8"))
        if state["search"] is None and (dsn := os.environ.get("PROVENANT_PG_DSN")):
            state["search"] = pg_search(dsn)
        yield

    app = FastAPI(title="Provenant reranker", lifespan=lifespan, **DOCS_OFF)

    @app.get("/health")
    def health() -> dict[str, Any]:
        return {"status": "ok", "model": state["scorer"].name, "drift_reference": state["reference"] is not None}

    def ranked(query: str, passages: list[str], top_k: int) -> list[tuple[int, float]]:
        with tracer.start_as_current_span("rerank", attributes={"passages": len(passages)}):
            scores = state["scorer"].score(query, passages)
        order = sorted(range(len(scores)), key=lambda i: (-scores[i], i))[:top_k]
        window["query_words"].append(float(len(query.split())))
        window["top_score"].append(scores[order[0]])
        return [(i, round(scores[i], 4)) for i in order]

    @app.post("/search")
    def search_corpus(req: SearchRequest) -> dict[str, Any]:
        if state["search"] is None:
            raise HTTPException(503, "search is off: set PROVENANT_PG_DSN")
        with tracer.start_as_current_span("search"):
            try:
                chunks = state["search"](req.query)
            except NotLoadedError as exc:
                raise HTTPException(503, str(exc)) from exc
        if not chunks:
            return {"results": []}
        return {
            "results": [
                {"chunk_id": c.chunk_id, "url": c.url, "source": c.source, "score": score, "text": c.text[:500]}
                for i, score in ranked(req.query, [c.text for c in chunks], req.top_k)
                for c in [chunks[i]]
            ]
        }

    @app.post("/rerank")
    def rerank(req: RerankRequest) -> dict[str, Any]:
        return {"results": [{"index": i, "score": score} for i, score in ranked(req.query, req.passages, req.top_k)]}

    @app.get("/drift")
    def drift_report() -> dict[str, Any]:
        if state["reference"] is None:
            raise HTTPException(503, "no drift reference: run scripts/train_reranker.py")
        return drift.check(state["reference"], {k: list(v) for k, v in window.items()})

    return app


app = create_app()
