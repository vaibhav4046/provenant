"""The notes brief: loading, resume after a stop, stale answers, honest status. Stub model, no network."""

from __future__ import annotations

import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any

import numpy as np
import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

from brief import keep_local_off_the_proxy, leaves_machine  # noqa: E402

from provenant.agent import AgentSystem  # noqa: E402
from provenant.generator import Generator  # noqa: E402
from provenant.lanes import parse_lanes  # noqa: E402
from provenant.llm import LLMClient  # noqa: E402
from provenant.notes import MemoryIndex, answer_all, cited_files, load_notes, report, state_key, status  # noqa: E402


class WordEmbedder:
    VOCAB = ("boiler", "car", "insurance", "service")

    async def embed(self, texts: list[str], *, purpose: str) -> np.ndarray:
        return np.array([[t.lower().count(w) + 0.01 for w in self.VOCAB] for t in texts], dtype="float32")


def write_notes(folder: Path) -> None:
    (folder / "home").mkdir(parents=True)
    (folder / "home" / "2026-03-02-boiler.md").write_text("The boiler service is due on 4 May.", encoding="utf-8")
    (folder / "car.txt").write_text("Car insurance renews on 1 June.", encoding="utf-8")
    (folder / ".secret.md").write_text("hidden", encoding="utf-8")
    (folder / "photo.jpg").write_bytes(b"\xff\xd8")


def test_load_notes_reads_text_files_only_and_takes_dates_from_names(tmp_path: Path) -> None:
    write_notes(tmp_path / "notes")
    chunks = load_notes(tmp_path / "notes")
    assert [c.source for c in chunks] == ["car.txt", "home/2026-03-02-boiler.md"]
    assert [c.published_at for c in chunks] == ["", "2026-03-02"]
    with pytest.raises(ValueError):
        load_notes(tmp_path / "missing")


def test_a_link_that_leaves_the_folder_is_not_read(tmp_path: Path) -> None:
    write_notes(tmp_path / "notes")
    (tmp_path / "outside.md").write_text("not yours to read", encoding="utf-8")
    try:
        (tmp_path / "notes" / "link.md").symlink_to(tmp_path / "outside.md")
    except OSError:
        pytest.skip("this system does not let a test make a link")
    assert "link.md" not in {c.source for c in load_notes(tmp_path / "notes")}


async def make(tmp_path: Path, settings: Any) -> tuple[AgentSystem, str]:
    chunks = load_notes(tmp_path / "notes")
    embedder = WordEmbedder()
    index = await MemoryIndex.build(chunks, embedder)  # type: ignore[arg-type]
    system = AgentSystem(index, embedder, Generator(LLMClient(settings)))  # type: ignore[arg-type]
    return system, state_key(chunks, system, system.config())


async def test_a_second_run_asks_nothing_and_a_changed_note_asks_again(
    tmp_path: Path, settings: Any, stub_litellm: dict[str, Any]
) -> None:
    write_notes(tmp_path / "notes")
    state = tmp_path / "state.jsonl"
    system, key = await make(tmp_path, settings)
    first = await answer_all(system, ["When is the boiler service?"], state, key)
    calls = stub_litellm["calls"]
    state.write_text(state.read_text(encoding="utf-8") + '\n{"half a li', encoding="utf-8")  # a killed run
    again = await answer_all(system, ["When is the boiler service?"], state, key)
    assert stub_litellm["calls"] == calls and again[0].response == first[0].response

    (tmp_path / "notes" / "home" / "2026-03-02-boiler.md").write_text("The boiler service moved.", encoding="utf-8")
    system2, key2 = await make(tmp_path, settings)
    assert key2 != key
    await answer_all(system2, ["When is the boiler service?"], state, key2)
    assert stub_litellm["calls"] > calls


async def test_one_failed_question_does_not_lose_the_others_and_runs_again(
    tmp_path: Path, settings: Any, stub_litellm: dict[str, Any]
) -> None:
    write_notes(tmp_path / "notes")
    state = tmp_path / "state.jsonl"
    system, key = await make(tmp_path, settings)
    stub_litellm["script"] = [ValueError("bad request")]
    questions = ["When is the boiler service?", "When does the car insurance renew?"]
    answers = await answer_all(system, questions, state, key)
    assert answers[0].error and not answers[1].error
    assert status(answers[0]) == "FAILED: run again"
    assert not (await answer_all(system, questions, state, key))[0].error
    assert "## 2. When does the car insurance renew?" in report(questions, answers)


async def test_the_report_names_the_source_and_flags_a_citation_to_nothing(
    tmp_path: Path, settings: Any, stub_litellm: dict[str, Any]
) -> None:
    write_notes(tmp_path / "notes")
    system, key = await make(tmp_path, settings)
    stub_litellm["script"] = ["car insurance", "Answer: 1 June\nEvidence: Car insurance renews on 1 June [1]."]
    ok = await answer_all(system, ["When does the car insurance renew?"], tmp_path / "a.jsonl", key)
    assert status(ok[0]) == "cited" and cited_files(ok[0]) == ["car.txt"]
    assert "`car.txt`" in report(["When does the car insurance renew?"], ok)

    uncited = ok[0].model_copy(update={"citations": {"cited": [], "unknown": []}})
    page = report(["When does the car insurance renew?"], [uncited])
    assert "Status: CHECK: no citation." in page and "Not a source. The search read:" in page

    bad = ok[0].model_copy(update={"citations": {"cited": [9], "unknown": [9]}})
    assert status(bad) == "CHECK: a citation points to no record"


def test_notes_stay_on_this_machine_unless_every_model_address_is_local() -> None:
    local = "http://127.0.0.1:8080/v1"
    bases = [lane.base for lane in parse_lanes("", "openai/m", default_base=local)]
    assert not leaves_machine(bases, "local:x")
    # LLM_LANES replaces LLM_API_BASE: a hosted lane, with or without a base, must stop the run.
    for spec in ("g=groq/openai/gpt-oss-120b", f"a=openai/m,base={local};b=openai/m,base=https://api.example.com/v1"):
        assert leaves_machine([lane.base for lane in parse_lanes(spec, "openai/m", default_base=local)], "local:x")
    assert leaves_machine([local], "openai/text-embedding-3-small")


def _server(seen: list[str]) -> ThreadingHTTPServer:
    """A tiny stand-in for a model server (or a proxy): it records each path and answers like the API."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:  # noqa: N802
            self.rfile.read(int(self.headers.get("content-length", 0)))
            seen.append(self.path)
            reply = {"id": "x", "object": "chat.completion", "created": 0, "model": "m", "choices": [
                {"index": 0, "finish_reason": "stop", "message": {"role": "assistant", "content": "ok"}}
            ], "usage": {"prompt_tokens": 1, "completion_tokens": 1, "total_tokens": 2}}  # fmt: skip
            body = json.dumps(reply).encode()
            self.send_response(200)
            self.send_header("content-type", "application/json")
            self.send_header("content-length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)

        def log_message(self, *args: object) -> None:
            pass

    server = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=server.serve_forever, daemon=True).start()
    return server


async def test_note_text_does_not_go_to_a_proxy(settings: Any, monkeypatch: pytest.MonkeyPatch) -> None:
    proxied: list[str] = []
    served: list[str] = []
    proxy, model = _server(proxied), _server(served)
    try:
        for name in ("NO_PROXY", "no_proxy"):
            monkeypatch.setenv(name, "")  # monkeypatch restores what keep_local_off_the_proxy changes
        for name in ("HTTP_PROXY", "http_proxy"):
            monkeypatch.setenv(name, f"http://127.0.0.1:{proxy.server_port}")
        monkeypatch.setenv("OPENAI_API_KEY", "local-server-no-key")
        keep_local_off_the_proxy()
        local = settings.model_copy(update={"llm_api_base": f"http://127.0.0.1:{model.server_port}/v1"})
        await LLMClient(local).complete([{"role": "user", "content": "private note"}], purpose="generation")
        assert served and not proxied
    finally:
        proxy.shutdown()
        model.shutdown()
