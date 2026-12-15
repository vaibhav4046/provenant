"""Unit tests for the 80% ASD-STE100 linter and verify_and_commit invariant check."""

from __future__ import annotations

import pytest

from provenant.ste_linter import lint_ste100


def test_clean_ste100_passes() -> None:
    text = (
        "# Provenant\n\n"
        "Provenant checks every [1] citation against HydraDB.\n"
        "High-risk findings lock in the Decision Inbox.\n\n"
        "1. Connect MCP to your AI.\n"
        "2. Check the sources before answering.\n"
    )
    res = lint_ste100(text)
    assert res.ok, res.errors
    assert res.errors == []


def test_banned_buzzword_fails() -> None:
    res = lint_ste100("Leverage our seamless cutting-edge paradigm today.")
    assert not res.ok
    codes = {e.code for e in res.errors}
    assert "BANNED_BUZZWORD" in codes


def test_sentence_and_step_word_limits() -> None:
    long_desc = " ".join(["word"] * 26) + "."
    res_desc = lint_ste100(long_desc)
    assert not res_desc.ok
    assert any(e.code == "SENTENCE_TOO_LONG" for e in res_desc.errors)

    long_step = "1. " + " ".join(["step"] * 21) + "."
    res_step = lint_ste100(long_step)
    assert not res_step.ok
    assert any(e.code == "SENTENCE_TOO_LONG" for e in res_step.errors)


def test_source_invariant_preservation_fails_on_dropped_citation_date_or_qualifier() -> None:
    raw = "On 2023-11-17, the board removed Sam Altman [1]. The claim is superseded and requires approval."
    dropped_cite = "On 2023-11-17, the board removed Sam Altman. The claim is superseded and requires approval."
    dropped_date = "The board removed Sam Altman [1]. The claim is superseded and requires approval."
    dropped_qual = "On 2023-11-17, the board removed Sam Altman [1]."

    assert any(e.code == "DROPPED_CITATION" for e in lint_ste100(dropped_cite, source_text=raw).errors)
    assert any(e.code == "DROPPED_NUMBER_OR_DATE" for e in lint_ste100(dropped_date, source_text=raw).errors)
    assert any(e.code == "DROPPED_QUALIFIER" for e in lint_ste100(dropped_qual, source_text=raw).errors)
    assert lint_ste100(raw, source_text=raw).ok


def test_harness_verify_and_commit_enforces_raw_draft_invariant(
    tmp_path: pytest.TempPathFactory, monkeypatch: pytest.MonkeyPatch
) -> None:
    import asyncio
    from pathlib import Path

    from provenant import audit, harness
    from provenant.harness import Harness
    from provenant.store import Store
    from tests.fakes import FakeSystem

    root = Path(str(tmp_path))
    monkeypatch.setattr(audit, "AUDIT_PATH", root / "audit.jsonl")
    monkeypatch.setattr(harness, "CUSTOM_POLICY_DIR", root / "custom")
    monkeypatch.setattr(harness, "_KEY_FILE", root / ".key")
    h = Harness(FakeSystem(), store=Store(root / "state.db"))  # type: ignore[arg-type]
    prep = asyncio.run(h.prepare_evidence("Where did Acme open an office?", mode="turbo"))
    out = h.verify_and_commit(
        prep["bundle_id"],
        "Answer: Austin\nEvidence: Acme opened an office in Austin [1].",
        raw_draft="Answer: Austin\nEvidence: Acme opened an office in Austin on 2024-01-10 [1].",
    )
    assert out["execution_directive"] == "HALT_FOR_HUMAN_DECISION"
    assert "POL-006" in out["decision"]["triggered_rules"]
    assert "ste_invariant" in (out["citations"].get("issues") or "")
    assert "ste_lint" in out
