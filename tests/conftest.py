"""Shared fixtures. Everything fake here (stub LLM, fictional articles) exists only in tests/ and never
produces a reported number: results/ is written exclusively by scripts/run_eval.py from real runs."""

from __future__ import annotations

import json
import re
import time
from datetime import UTC, datetime
from pathlib import Path
from types import SimpleNamespace
from typing import Any

import pytest

from provenant.config import Settings, get_settings
from provenant.dataset import Article, doc_id_for
from provenant.graph_store import check_health

ROOT = Path(__file__).resolve().parents[1]


def hydradb_up() -> bool:
    try:
        return check_health(get_settings(), timeout_s=1.0)
    except Exception:  # noqa: BLE001
        return False


def pytest_collection_modifyitems(config: Any, items: list[Any]) -> None:
    up = hydradb_up()
    data = (ROOT / "data" / "corpus.json").exists() and (ROOT / "data" / "MultiHopRAG.json").exists()
    for item in items:
        if "hydradb" in item.keywords and not up:
            item.add_marker(pytest.mark.skip(reason="HydraDB not running (make up)"))
        if "dataset" in item.keywords and not data:
            item.add_marker(pytest.mark.skip(reason="dataset not downloaded (make data)"))


@pytest.fixture(autouse=True)
def _no_local_lanes(monkeypatch: pytest.MonkeyPatch) -> None:
    """get_settings() loads the developer's .env into os.environ; unit tests must not see its live lanes."""
    monkeypatch.delenv("LLM_LANES", raising=False)


@pytest.fixture(autouse=True)
def _no_live_sanctions(monkeypatch: pytest.MonkeyPatch, request: pytest.FixtureRequest) -> None:
    """Harness tests must not depend on whether the live sanctions namespace is loaded (opt in: mark 'hydradb')."""
    if "hydradb" in request.keywords:
        return
    from provenant import screening

    async def none(*_a: Any, **_k: Any) -> list[dict[str, Any]]:
        return []

    monkeypatch.setattr(screening, "screen_graph_entities", none)


@pytest.fixture(autouse=True)
def _isolated_preference_log(monkeypatch: pytest.MonkeyPatch, tmp_path: Path) -> None:
    """Harness flows log preference pairs; tests must never write the real artifacts/ file."""
    from provenant import preference_logger

    monkeypatch.setattr(preference_logger, "PATH", tmp_path / "preference_pairs.jsonl")


@pytest.fixture
def settings(tmp_path: Path) -> Settings:
    return Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_model="stub-model",
        llm_provider="openai",
        price_input_per_mtok=1.0,
        price_output_per_mtok=2.0,
        price_embed_per_mtok=0.1,
        max_usd_budget=1.0,
        artifacts_dir=tmp_path / "artifacts",
        results_dir=tmp_path / "results",
        llm_max_retries=2,
    )


class StubCompletion:
    """Mimics the parts of a litellm ModelResponse we read."""

    def __init__(self, text: str, pt: int = 100, ct: int = 20) -> None:
        self.choices = [SimpleNamespace(message=SimpleNamespace(content=text))]
        self.usage = SimpleNamespace(prompt_tokens=pt, completion_tokens=ct)


@pytest.fixture
def stub_litellm(monkeypatch: pytest.MonkeyPatch) -> dict[str, Any]:
    """Replace litellm.acompletion. `state['script']` is a list of texts/exceptions returned in order;
    when empty, answers in the generator's format citing record [1]."""
    import litellm

    state: dict[str, Any] = {"calls": 0, "script": [], "messages": [], "models": []}

    async def fake(**kwargs: Any) -> StubCompletion:
        state["calls"] += 1
        state["messages"].append(kwargs["messages"])
        state["models"].append(kwargs.get("model"))
        if state["script"]:
            nxt = state["script"].pop(0)
            if isinstance(nxt, BaseException):
                raise nxt
            return StubCompletion(nxt)
        user = kwargs["messages"][-1]["content"]
        m = re.search(r"\[1\] [A-Z]+(?: \([^)]*\))?: (.+)", user)
        first = (m.group(1) if m else "nothing").split(".")[0][:120]
        return StubCompletion(f"Answer: {first}\nEvidence: {first} [1].")

    monkeypatch.setattr(litellm, "acompletion", fake)
    return state


def make_article(title: str, body: str, day: str, source: str = "Example Wire", url: str | None = None) -> Article:
    import hashlib

    url = url or f"https://news.example/{re.sub(r'[^a-z0-9]+', '-', title.lower())}"
    return Article(
        doc_id=doc_id_for(url),
        url=url,
        title=title,
        source=source,
        author="",
        category="business",
        published_at=datetime.fromisoformat(day).replace(tzinfo=UTC),
        published_at_ok=True,
        body=body,
        raw_body_sha256=hashlib.sha256(body.encode()).hexdigest(),
    )


@pytest.fixture
def namespace() -> str:
    return f"test-{int(time.time() * 1000)}"


def write_json(path: Path, data: Any) -> Path:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data), encoding="utf-8")
    return path
