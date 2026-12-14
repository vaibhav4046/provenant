"""Static + runtime proof of the fairness contract and of zero gold leakage."""

from __future__ import annotations

import ast
from pathlib import Path

import pytest

from provenant.config import Settings
from provenant.dataset import Question
from provenant.generator import Generator
from provenant.llm import LLMClient

SRC = Path(__file__).resolve().parents[1] / "src" / "provenant"
# Code on the answering path. None of it may touch gold data.
ANSWER_PATH = [
    "retriever.py",
    "generator.py",
    "systems.py",
    "graph_store.py",
    "extraction.py",
    "ingestion.py",
    "schema.py",
    "llm.py",
    "tokens.py",
    "factory.py",
    "baselines/vector_rag.py",
    "baselines/rerank_rag.py",
    "baselines/index.py",
    "api/server.py",
]
FORBIDDEN_NAMES = {
    "GoldRecord",
    "load_gold",
    "load_split",
    "Evidence",
    "evidence_list",
    "question_type",
    "gold",
    "gold_answer",
    "gold_by",
}
# string literals may say "gold" in prose; they may not name gold files or fields
FORBIDDEN_STRINGS = {"MultiHopRAG.json", "evidence_list", "gold_answer", "question_type"}


def _names(path: Path) -> set[str]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    found: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            found.add(node.id)
        elif isinstance(node, ast.Attribute):
            found.add(node.attr)
        elif isinstance(node, ast.alias):
            found.add(node.name.split(".")[-1])
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            found.update(w for w in FORBIDDEN_STRINGS if w in node.value)
    return found


@pytest.mark.parametrize("rel", ANSWER_PATH)
def test_answer_path_never_references_gold(rel: str) -> None:
    path = SRC / rel
    if not path.exists():
        pytest.skip(f"{rel} not present")
    leaked = _names(path) & (FORBIDDEN_NAMES | FORBIDDEN_STRINGS)
    if rel == "api/server.py":
        leaked -= {"question_type", "gold"}  # presets show the gold answer to humans AFTER answering, see server.py
    assert not leaked, f"{rel} references gold-only names: {sorted(leaked)}"


def test_question_type_carries_no_answer() -> None:
    assert set(Question.model_fields) == {"qid", "query"}


def test_no_benchmark_strings_hardcoded_in_answer_path() -> None:
    """No hard-coded MultiHop-RAG publishers or answer templates in code that answers questions."""
    suspicious = ["TechCrunch", "The Verge", "Engadget", "Sporting News", "Fortune", "Insufficient information"]
    for rel in ANSWER_PATH:
        path = SRC / rel
        if not path.exists() or rel in {"generator.py", "dataset.py"}:
            continue
        text = path.read_text(encoding="utf-8")
        hits = [s for s in suspicious if s in text]
        assert not hits, f"{rel} hard-codes {hits}"


def test_temperature_must_be_zero() -> None:
    with pytest.raises(ValueError):
        Settings(_env_file=None, gen_temperature=0.7)  # type: ignore[call-arg]


def test_one_generation_contract_for_every_system(settings: Settings) -> None:
    from provenant.baselines.rerank_rag import RerankRAG
    from provenant.baselines.vector_rag import VectorRAG
    from provenant.retriever import Manifest, ProvenantSystem

    client = LLMClient(settings)
    gen = Generator(client)
    systems = [
        VectorRAG(index=None, embedder=None, generator=gen),  # type: ignore[arg-type]
        RerankRAG(index=None, embedder=None, generator=gen, reranker=None),  # type: ignore[arg-type]
        ProvenantSystem(
            graph=type("G", (), {"namespace": "x"})(),
            generator=gen,  # type: ignore[arg-type]
            manifest=Manifest(Path("/nonexistent")),
        ),
    ]
    contracts = [s.generation_contract() for s in systems]
    assert all(c == contracts[0] for c in contracts)
    assert contracts[0]["temperature"] == 0 and contracts[0]["max_tokens"] == settings.gen_max_tokens


def test_factory_shares_one_generator_and_client() -> None:
    src = (SRC / "factory.py").read_text(encoding="utf-8")
    assert src.count("Generator(client)") == 1, "exactly one generator instance is built and shared"


def test_vector_baselines_match_spec() -> None:
    from provenant.baselines import index, rerank_rag, vector_rag

    assert (index.CHUNK_TOKENS, index.CHUNK_OVERLAP) == (512, 64)
    assert vector_rag.TOP_K == 6 and (rerank_rag.CANDIDATES, rerank_rag.TOP_K) == (20, 6)
    assert "IndexFlatIP" in (SRC / "baselines" / "index.py").read_text(encoding="utf-8")
