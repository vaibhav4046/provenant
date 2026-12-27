"""Build the three AnsweringSystems with ONE shared LLM client + generator (the parity contract)."""

from __future__ import annotations

import hashlib
import json
import os
from typing import Any

from selfgraph import SelfGraph

from .baselines.index import VectorIndex
from .baselines.rerank_rag import CrossEncoderReranker, RerankRAG
from .baselines.vector_rag import VectorRAG
from .config import Settings, get_settings
from .generator import Generator
from .llm import Embedder, LLMClient
from .retriever import ProvenantSystem, load_config
from .schema import SCHEMA_VERSION
from .systems import AnsweringSystem

ALL_SYSTEMS = ("vector_rag", "vector_rerank_rag", "provenant_hydradb")
# Opt-in (they need PostgreSQL with pgvector, see scripts/pg_load.py).
PG_SYSTEMS = ("pgvector_rag", "langgraph_agent")
PG_DSN_DEFAULT = "postgresql://provenant:provenant@127.0.0.1:5536/provenant"


def build_systems(
    names: list[str], *, graph: SelfGraph | None, settings: Settings | None = None, client: LLMClient | None = None
) -> tuple[dict[str, AnsweringSystem], LLMClient]:
    s = settings or get_settings()
    client = client or LLMClient(s)
    generator = Generator(client)
    out: dict[str, AnsweringSystem] = {}
    index: VectorIndex | None = None
    embedder = Embedder(s, client.tracker)
    for name in names:
        if name in {"vector_rag", "vector_rerank_rag"} and index is None:
            index = VectorIndex.load(s.artifacts_dir)
        if name == "vector_rag":
            assert index is not None
            out[name] = VectorRAG(index, embedder, generator)
        elif name == "vector_rerank_rag":
            assert index is not None
            out[name] = RerankRAG(index, embedder, generator, CrossEncoderReranker(s.reranker_model))
        elif name == "provenant_hydradb":
            if graph is None:
                raise ValueError("provenant_hydradb needs a live HydraDB graph")
            out[name] = ProvenantSystem(graph, generator)
        elif name in PG_SYSTEMS:
            from .pgindex import PgVectorIndex

            pg = PgVectorIndex(os.environ.get("PROVENANT_PG_DSN", PG_DSN_DEFAULT))
            if name == "pgvector_rag":
                rag = VectorRAG(pg, embedder, generator)  # type: ignore[arg-type]
                rag.name = name
                out[name] = rag
            else:
                from .agent import AgentSystem

                out[name] = AgentSystem(pg, embedder, generator)
        else:
            raise ValueError(f"unknown system {name!r}; choose from {ALL_SYSTEMS + PG_SYSTEMS}")
    return out, client


def system_fingerprint(system: AnsweringSystem, settings: Settings | None = None) -> str:
    s = settings or get_settings()
    extra: dict[str, Any] = {"contract": system.generation_contract(), "schema": SCHEMA_VERSION}
    if system.name == "provenant_hydradb":
        cfg = load_config().model_dump()
        if cfg.get("candidate_budget_x") == 1.5:  # added later; the default keeps the published fingerprints
            cfg.pop("candidate_budget_x")
        if cfg.get("include_graph_bridges") is False:
            cfg.pop("include_graph_bridges")
        extra["config"] = cfg
        extra["namespace"] = s.hydradb_namespace
    elif system.name == "vector_rerank_rag":
        extra["reranker"] = s.reranker_model
        extra["embedding"] = s.embedding_model
    else:
        extra["embedding"] = s.embedding_model
        if system.name == "pgvector_rag":
            extra["index"] = "pgvector"
        elif system.name == "langgraph_agent":
            extra["index"] = "pgvector"
            extra["agent"] = system.config()  # type: ignore[attr-defined]
    return hashlib.sha256(json.dumps(extra, sort_keys=True, default=str).encode()).hexdigest()[:16]
