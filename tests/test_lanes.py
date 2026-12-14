"""Lanes: several providers serving one model, used together without breaking fairness."""

from __future__ import annotations

from typing import Any

import pytest

from provenant.config import Settings
from provenant.lanes import CURRENT_LANE, LaneSpecError, base_model, parse_lanes
from provenant.llm import DailyRateLimitError, LLMClient

SPEC = "groq=groq/openai/gpt-oss-120b,tpm=8000,tpd=200000; openrouter=openrouter/openai/gpt-oss-120b:free,rpd=2"


def test_parse_and_same_model_rule() -> None:
    lanes = parse_lanes(SPEC, "unused")
    assert [ln.name for ln in lanes] == ["groq", "openrouter"]
    assert lanes[0].tpd == 200000 and lanes[1].rpd == 2
    assert base_model("openrouter/openai/gpt-oss-120b:free") == base_model("groq/openai/gpt-oss-120b")
    with pytest.raises(LaneSpecError, match="same model"):
        parse_lanes("a=groq/openai/gpt-oss-120b; b=openai/gpt-4o-mini", "unused")
    with pytest.raises(LaneSpecError):
        parse_lanes("a=groq/openai/gpt-oss-120b,bogus=1", "unused")
    assert parse_lanes("", "openai/gpt-4o-mini")[0].model == "openai/gpt-4o-mini"


def _client(settings: Settings) -> LLMClient:
    return LLMClient(settings.model_copy(update={"llm_lanes": SPEC}))


async def test_calls_go_to_the_current_lane_and_contract_lists_lanes(
    settings: Settings, stub_litellm: dict[str, Any]
) -> None:
    client = _client(settings)
    assert client.generation_contract()["lanes"] == [ln.model for ln in client.lanes]
    await client.complete([{"role": "user", "content": "a"}], purpose="t")  # no lane set: primary
    token = CURRENT_LANE.set("openrouter")
    try:
        await client.complete([{"role": "user", "content": "b"}], purpose="t")
    finally:
        CURRENT_LANE.reset(token)
    assert stub_litellm["models"] == ["groq/openai/gpt-oss-120b", "openrouter/openai/gpt-oss-120b:free"]
    assert client.usage.snapshot()["openrouter"]["requests"] == 1


async def test_exhausted_lane_fails_over_and_all_exhausted_raises(
    settings: Settings, stub_litellm: dict[str, Any]
) -> None:
    client = LLMClient(
        settings.model_copy(
            update={"llm_lanes": "a=groq/openai/gpt-oss-120b,rpd=2; b=openrouter/openai/gpt-oss-120b:free,rpd=1"}
        )
    )
    for i in range(3):  # 2 on lane a, then a's daily cap moves the third to lane b
        c = await client.complete([{"role": "user", "content": f"q{i}"}], purpose="t")
    assert c.lane == "b"
    assert stub_litellm["models"][-1] == "openrouter/openai/gpt-oss-120b:free"
    with pytest.raises(DailyRateLimitError):
        await client.complete([{"role": "user", "content": "q4"}], purpose="t")
    assert stub_litellm["calls"] == 3  # the fourth request was never sent


class _Overloaded(Exception):
    status_code = 503


async def test_overloaded_lane_hands_the_call_to_the_next_lane(
    settings: Settings, stub_litellm: dict[str, Any], monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr("provenant.llm.asyncio.sleep", _no_sleep)
    spec = (
        "google=openai/gemma-4-26b-a4b-it,base=https://generativelanguage.googleapis.com/v1beta/openai,seed=0;"
        " openrouter=openrouter/google/gemma-4-26b-a4b-it:free"
    )
    client = LLMClient(settings.model_copy(update={"llm_lanes": spec}))
    assert client.lanes[0].base.endswith("/openai") and client.lanes[0].seed is False
    stub_litellm["script"] = [_Overloaded("busy")] * 3  # google: first try + 2 quick retries, then fail over
    c = await client.complete([{"role": "user", "content": "q"}], purpose="t")
    assert c.lane == "openrouter" and not c.cached
    assert stub_litellm["models"] == ["openai/gemma-4-26b-a4b-it"] * 3 + ["openrouter/google/gemma-4-26b-a4b-it:free"]
    again = await client.complete([{"role": "user", "content": "q"}], purpose="t")  # cached for every lane
    assert again.cached and stub_litellm["calls"] == 4


async def _no_sleep(_s: float) -> None:
    return None


async def test_free_lanes_spend_nothing_and_paid_fallback_is_counted(
    settings: Settings, stub_litellm: dict[str, Any]
) -> None:
    spec = "groq_free=groq/openai/gpt-oss-120b,rpd=1,free=1; groq_paid=groq/openai/gpt-oss-120b"
    client = LLMClient(settings.model_copy(update={"llm_lanes": spec}))
    a = await client.complete([{"role": "user", "content": "q1"}], purpose="t")
    b = await client.complete([{"role": "user", "content": "q2"}], purpose="t")  # free lane's day cap -> paid
    assert (a.lane, a.usd) == ("groq_free", 0.0)
    assert b.lane == "groq_paid" and b.usd > 0
    assert client.tracker.spent_usd == b.usd  # the budget breaker sees only real spend
