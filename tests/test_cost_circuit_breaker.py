from __future__ import annotations

import json

import pytest

from provenant.cost_tracker import BudgetExceededError, CostTracker, Price, UnknownPriceError, resolve_price
from provenant.llm import LLMClient


def test_price_math_is_exact() -> None:
    assert Price(1.0, 2.0).cost(1_000_000, 500_000) == pytest.approx(2.0)


def test_reserve_trips_before_overspend(tmp_path) -> None:  # type: ignore[no-untyped-def]
    t = CostTracker(1.0, tmp_path / "ledger.json")
    r = t.reserve(0.6)
    with pytest.raises(BudgetExceededError):
        t.reserve(0.5)  # 0.6 reserved + 0.5 > 1.0
    t.record("generation", 1000, 100, 0.55, r)
    assert t.spent_usd == pytest.approx(0.55) and t.reserved_usd == 0
    with pytest.raises(BudgetExceededError):
        t.reserve(0.46)
    t.reserve(0.45)  # exactly up to the cap is allowed


def test_ledger_persists_across_processes(tmp_path) -> None:  # type: ignore[no-untyped-def]
    path = tmp_path / "ledger.json"
    t = CostTracker(5.0, path)
    t.record("extraction", 10, 5, 0.25)
    t2 = CostTracker(5.0, path)
    assert t2.spent_usd == pytest.approx(0.25)
    assert json.loads(path.read_text())["buckets"]["extraction"]["calls"] == 1


def test_unknown_price_refuses() -> None:
    with pytest.raises(UnknownPriceError):
        resolve_price("definitely-not-a-model-xyz", None, None)


async def test_breaker_blocks_the_api_call_itself(settings, stub_litellm) -> None:  # type: ignore[no-untyped-def]
    client = LLMClient(settings.model_copy(update={"max_usd_budget": 0.0001}))
    with pytest.raises(BudgetExceededError):
        await client.complete([{"role": "user", "content": "hello " * 200}], purpose="generation")
    assert stub_litellm["calls"] == 0, "the breaker must trip BEFORE spending"


async def test_cost_recorded_and_cache_hit_is_free(settings, stub_litellm) -> None:  # type: ignore[no-untyped-def]
    client = LLMClient(settings)
    msgs = [{"role": "user", "content": "What is 2+2?"}]
    a = await client.complete(msgs, purpose="generation")
    assert a.usd == pytest.approx((100 * 1.0 + 20 * 2.0) / 1e6) and not a.cached
    b = await client.complete(msgs, purpose="generation")
    assert b.cached and b.usd == 0 and b.text == a.text and stub_litellm["calls"] == 1
    assert client.tracker.snapshot()["buckets"]["generation"]["calls"] == 1


async def test_transient_errors_retried_with_backoff(settings, stub_litellm, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    import asyncio

    async def no_sleep(_s: float) -> None:
        return None

    monkeypatch.setattr(asyncio, "sleep", no_sleep)

    class RateLimitError(Exception):
        status_code = 429

    stub_litellm["script"] = [RateLimitError("slow down"), "Answer: 4\nEvidence: none"]
    c = await LLMClient(settings).complete([{"role": "user", "content": "2+2"}], purpose="generation")
    assert c.text.startswith("Answer: 4") and stub_litellm["calls"] == 2


async def test_non_transient_error_not_retried_and_reservation_released(settings, stub_litellm) -> None:  # type: ignore[no-untyped-def]
    stub_litellm["script"] = [ValueError("bad request")]
    client = LLMClient(settings)
    with pytest.raises(ValueError):
        await client.complete([{"role": "user", "content": "x"}], purpose="generation")
    assert stub_litellm["calls"] == 1 and client.tracker.reserved_usd == 0
