"""Host mode: no API key. Prompts are queued for the host AI; its answers are matched back by the same key."""

import asyncio
import json

from provenant.config import Settings
from provenant.llm import HOST_PENDING, LLMClient


def _client(tmp_path):
    s = Settings(
        _env_file=None,  # type: ignore[call-arg]
        llm_model="host/claude-haiku-5-5",
        llm_lanes="",
        price_input_per_mtok=0.10,
        price_output_per_mtok=0.50,
        max_usd_budget=1.0,
        artifacts_dir=tmp_path / "artifacts",
        results_dir=tmp_path / "results",
    )
    return LLMClient(s)


def test_prompt_is_queued_then_answer_is_scored(tmp_path):
    msgs = [{"role": "system", "content": "Answer briefly."}, {"role": "user", "content": "Who leads Acme?"}]
    c = _client(tmp_path)
    first = asyncio.run(c.complete(msgs, purpose="generation"))
    assert first.text.startswith(HOST_PENDING) and first.completion_tokens == 0
    pending = tmp_path / "results" / "host" / "pending.jsonl"
    row = json.loads(pending.read_text(encoding="utf-8").splitlines()[0])
    assert row["messages"] == msgs
    (tmp_path / "results" / "host" / "answers_b1.jsonl").write_text(
        json.dumps({"key": row["key"], "text": "Answer: Lee\nEvidence: Lee runs Acme [1]"}) + "\n", encoding="utf-8"
    )
    got = asyncio.run(_client(tmp_path).complete(msgs, purpose="generation"))
    assert got.text.startswith("Answer: Lee") and got.prompt_tokens > 0 and got.completion_tokens > 0
    assert got.usd == 0.0


def test_same_prompt_is_queued_once(tmp_path):
    c = _client(tmp_path)
    msgs = [{"role": "user", "content": "q"}]
    for _ in range(3):
        assert asyncio.run(c.complete(msgs, purpose="generation")).text.startswith(HOST_PENDING)
    assert len((tmp_path / "results" / "host" / "pending.jsonl").read_text(encoding="utf-8").splitlines()) == 1
