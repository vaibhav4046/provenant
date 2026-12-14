"""Rate limits (HTTP 429) are waited out, as the provider asks, instead of failing the article or question."""

from __future__ import annotations

import asyncio
from typing import Any

import pytest

from provenant import llm as llm_mod
from provenant.config import Settings
from provenant.llm import LLMClient, _retry_after_s, _TokenPacer


class FakeRateLimit(Exception):
    status_code = 429

    def __init__(self, msg: str) -> None:
        super().__init__(msg)


@pytest.fixture
def no_sleep(monkeypatch: pytest.MonkeyPatch) -> list[float]:
    slept: list[float] = []
    real_sleep = asyncio.sleep

    async def fake_sleep(s: float) -> None:
        if s > 0:  # asyncio is one module: the test's own sleep(0) yields come through here too
            slept.append(s)
        await real_sleep(0)

    monkeypatch.setattr(llm_mod.asyncio, "sleep", fake_sleep)
    return slept


def test_retry_after_parsing() -> None:
    assert _retry_after_s(FakeRateLimit("Please try again in 11.9475s. Need more tokens?")) == pytest.approx(11.9475)
    assert _retry_after_s(FakeRateLimit("try again in 1m2.5s")) == pytest.approx(62.5)
    assert _retry_after_s(FakeRateLimit("try again in 250ms")) == pytest.approx(0.25)
    assert _retry_after_s(FakeRateLimit("no hint here")) is None


async def test_rate_limit_waits_and_succeeds(
    settings: Settings, stub_litellm: dict[str, Any], no_sleep: list[float]
) -> None:
    # More 429s than llm_max_retries (2): they use the separate rate-limit budget, so the call still succeeds.
    stub_litellm["script"] = [FakeRateLimit("Rate limit reached. Please try again in 3s.")] * 4 + ["Answer: ok"]
    out = await LLMClient(settings).complete([{"role": "user", "content": "q"}], purpose="t")
    assert out.text == "Answer: ok"
    assert stub_litellm["calls"] == 5
    assert no_sleep[:4] == [pytest.approx(3.5)] * 4  # provider's wait + 0.5 s margin


async def test_request_too_large_is_not_retried(
    settings: Settings, stub_litellm: dict[str, Any], no_sleep: list[float]
) -> None:
    stub_litellm["script"] = [FakeRateLimit("Request too large for model on tokens per minute (TPM)")]
    client = LLMClient(settings)
    with pytest.raises(FakeRateLimit):
        await client.complete([{"role": "user", "content": "q"}], purpose="t")
    assert stub_litellm["calls"] == 1
    assert client.tracker.spent_usd == 0.0  # reservation released, nothing recorded


async def test_token_pacer_holds_back_over_budget(no_sleep: list[float]) -> None:
    pacer = _TokenPacer(tpm=1000)
    await pacer.acquire(600)
    assert no_sleep == []
    # Second request would exceed 1000 tokens in the window: the pacer must wait (sleep is stubbed, so
    # cancel after the first wait instead of spinning).
    task = asyncio.create_task(pacer.acquire(600))
    while not no_sleep:
        await asyncio.sleep(0)
    task.cancel()
    assert no_sleep[0] > 0


async def test_daily_quota_stops_immediately(
    settings: Settings, stub_litellm: dict[str, Any], no_sleep: list[float]
) -> None:
    from provenant.llm import DailyRateLimitError

    stub_litellm["script"] = [
        FakeRateLimit("Rate limit reached on tokens per day (TPD): Limit 200000. try again in 7m")
    ]
    with pytest.raises(DailyRateLimitError):
        await LLMClient(settings).complete([{"role": "user", "content": "q"}], purpose="t")
    assert stub_litellm["calls"] == 1 and no_sleep == []


def test_strip_thoughts_removes_inline_reasoning() -> None:
    from provenant.llm import strip_thoughts

    assert strip_thoughts("<thought>Paris is the capital.\n</thought>Paris") == "Paris"
    assert strip_thoughts("<think>x</think>Answer: Yes") == "Answer: Yes"
    assert strip_thoughts("Answer: No") == "Answer: No"
