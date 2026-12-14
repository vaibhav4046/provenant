"""Approve in the chat: the host asks the human (MCP elicitation). Nothing the model sends can decide a ticket."""

from __future__ import annotations

import inspect
from types import SimpleNamespace
from typing import Any

import pytest
from mcp.server.elicitation import (
    AcceptedElicitation,
    CancelledElicitation,
    DeclinedElicitation,
    render_elicitation_schema,
)

from provenant import audit, mcp_server
from provenant.harness import Harness
from provenant.store import Store, use_tenant
from tests.fakes import FakeSystem


class FakeCtx:
    """Just enough of mcp's Context: lifespan harness, headers, client capabilities and elicit()."""

    def __init__(self, h: Harness, answer: Any = None, can_elicit: bool = True, headers: dict | None = None) -> None:
        self.request_context = SimpleNamespace(lifespan_context=SimpleNamespace(harness=h))
        self.headers = headers
        self.client_capabilities = SimpleNamespace(elicitation=object() if can_elicit else None)
        self.answer, self.asked = answer, []

    async def elicit(self, message: str, schema: type) -> Any:
        self.asked.append((message, schema))
        return self.answer(schema) if callable(self.answer) else self.answer


def _form(schema: type, decision: str = "Approve", reviewer: str = "Priya Shah",
          reason: str = "Checked the draft.") -> Any:
    return AcceptedElicitation(data=schema(decision=decision, reviewer=reviewer, reason=reason))


@pytest.fixture
def h(tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(audit, "AUDIT_PATH", tmp_path / "audit.jsonl")
    monkeypatch.delenv("PROVENANT_USER", raising=False)
    use_tenant(None)
    return Harness(FakeSystem(), store=Store(tmp_path / "s.db"))  # type: ignore[arg-type]


def _tickets(h: Harness, n: int = 2) -> list[str]:
    return [h.store.open_ticket(None, "HIGH", ["POL-001"], f"case {i}", {"question": "q", "draft": f"draft {i}"})
            for i in range(n)]


def _status(h: Harness) -> dict[str, str]:
    return {t["id"]: t["status"] for t in h.store.tickets(None)}


async def test_accepted_form_records_the_humans_decision_on_the_oldest_ticket(h) -> None:  # type: ignore[no-untyped-def]
    first, second = _tickets(h)
    ctx = FakeCtx(h, _form)
    out = await mcp_server.provenant_review_next(ctx)
    assert out["recorded"] is True and out["disposition"] == "APPROVE_RELEASE" and out["ticket_id"] == first
    t = h.store.tickets("DECIDED")[0]
    assert t["reviewer"] == "Priya Shah" and t["rationale"] == "Checked the draft."
    assert _status(h)[second] == "PENDING"
    assert audit.verify()["ok"] is True
    assert first in ctx.asked[0][0] and "draft 0" in ctx.asked[0][0]


async def test_each_choice_maps_to_its_disposition(h) -> None:  # type: ignore[no-untyped-def]
    want = {"Close as false alarm": "CLOSE_FALSE_POSITIVE", "Keep watching": "ENHANCED_MONITORING",
            "Escalate": "ESCALATE_REGULATORY_LEGAL", "Reject": "REJECT_OR_EXIT"}
    _tickets(h, len(want))
    got = [(await mcp_server.provenant_review_next(FakeCtx(h, lambda s, d=d: _form(s, d))))["disposition"]
           for d in want]
    assert got == list(want.values())


@pytest.mark.parametrize("answer", [DeclinedElicitation(), CancelledElicitation()])
async def test_decline_or_cancel_records_nothing(h, answer) -> None:  # type: ignore[no-untyped-def]
    _tickets(h, 1)
    out = await mcp_server.provenant_review_next(FakeCtx(h, answer))
    assert out["recorded"] is False and set(_status(h).values()) == {"PENDING"}
    assert not audit.AUDIT_PATH.exists()


async def test_skip_records_nothing(h) -> None:  # type: ignore[no-untyped-def]
    _tickets(h, 1)
    out = await mcp_server.provenant_review_next(FakeCtx(h, lambda s: _form(s, "Skip", reason="")))
    assert out["recorded"] is False and "skipped" in out and set(_status(h).values()) == {"PENDING"}


async def test_host_without_elicitation_gets_the_dashboard_link_and_nothing_is_recorded(h) -> None:  # type: ignore[no-untyped-def]
    _tickets(h, 1)
    ctx = FakeCtx(h, _form, can_elicit=False)
    out = await mcp_server.provenant_review_next(ctx)
    assert out["dashboard"] == "http://localhost:5173/#/dashboard/inbox" and out["note"] and out["recorded"] is False
    assert ctx.asked == [] and set(_status(h).values()) == {"PENDING"}


@pytest.mark.parametrize("name", ["Claude", "gpt-5 agent", "my assistant bot"])
async def test_ai_looking_reviewer_name_is_rejected(h, name) -> None:  # type: ignore[no-untyped-def]
    _tickets(h, 1)
    out = await mcp_server.provenant_review_next(FakeCtx(h, lambda s: _form(s, reviewer=name)))
    assert out["recorded"] is False and "human reviewer" in out["error"]
    assert set(_status(h).values()) == {"PENDING"}


async def test_short_reason_is_rejected(h) -> None:  # type: ignore[no-untyped-def]
    _tickets(h, 1)
    out = await mcp_server.provenant_review_next(FakeCtx(h, lambda s: _form(s, reason="ok")))
    assert out["recorded"] is False and "10 characters" in out["error"]


async def test_a_host_that_claims_forms_but_fails_records_nothing(h) -> None:  # type: ignore[no-untyped-def]
    _tickets(h, 1)

    def boom(_s: type) -> Any:
        raise RuntimeError("method not found")

    out = await mcp_server.provenant_review_next(FakeCtx(h, boom))
    assert out["recorded"] is False and "dashboard" in out and set(_status(h).values()) == {"PENDING"}


async def test_empty_queue_and_queue_listing_are_per_tenant_and_oldest_first(h) -> None:  # type: ignore[no-untyped-def]
    assert (await mcp_server.provenant_review_next(FakeCtx(h, _form)))["waiting"] == 0
    first, _ = _tickets(h)
    use_tenant("bob")
    h.store.open_ticket(None, "LOW", [], "bob case", {})
    use_tenant(None)
    q = mcp_server.provenant_review_queue(FakeCtx(h), limit=5)
    assert q["waiting"] == 2 and q["tickets"][0]["id"] == first  # bob's ticket is not in the default queue
    qb = mcp_server.provenant_review_queue(FakeCtx(h, headers={"x-provenant-user": "Bob"}))
    assert qb["waiting"] == 1 and qb["tickets"][0]["summary"] == "bob case"


def test_no_tool_argument_can_carry_a_decision() -> None:
    assert list(inspect.signature(mcp_server.provenant_review_next).parameters) == ["ctx"]
    assert list(inspect.signature(mcp_server.provenant_review_queue).parameters) == ["ctx", "limit"]
    schema = render_elicitation_schema(mcp_server._ReviewForm)  # the host can render the form
    choices = schema["properties"]["decision"]["enum"]
    assert choices[0] == "Approve" and "Skip" in choices


def test_record_disposition_tool_stays_disabled_over_mcp(h, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    monkeypatch.delenv("PROVENANT_ALLOW_MCP_DISPOSITION", raising=False)
    (tid,) = _tickets(h, 1)
    out = mcp_server.provenant_record_disposition(tid, "APPROVE_RELEASE", "a.reviewer", "Checked by a person.", True,
                                                  FakeCtx(h))
    assert "error" in out and set(_status(h).values()) == {"PENDING"}
