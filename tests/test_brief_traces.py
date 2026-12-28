"""LangGraph uploads its state, note passages included, when tracing is switched on by the shell or by `.env`."""

from __future__ import annotations

import os
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "scripts"))

import brief  # noqa: E402

SWITCHES = ("LANGSMITH_TRACING", "LANGSMITH_TRACING_V2", "LANGCHAIN_TRACING", "LANGCHAIN_TRACING_V2")


def test_tracing_that_is_on_is_switched_off(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in SWITCHES:
        monkeypatch.setenv(name, "true")
    brief.keep_traces_local()
    assert [os.environ[name] for name in SWITCHES] == ["false"] * len(SWITCHES)


def test_tracing_that_is_unset_is_pinned_off_before_the_env_file_is_read(monkeypatch: pytest.MonkeyPatch) -> None:
    for name in SWITCHES:
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)
    brief.keep_traces_local()
    assert [os.environ.get(name) for name in SWITCHES] == ["false"] * len(SWITCHES)
