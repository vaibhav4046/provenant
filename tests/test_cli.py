"""provenant CLI: argument parsing, exit-code mapping, and the offline commands against a temp state dir."""

from __future__ import annotations

import json

import pytest

from provenant import audit, cli, store


def test_parser_reads_every_subcommand() -> None:
    p = cli.build_parser()
    a = p.parse_args(["prepare", "Who sued Acme?", "--hops", "2", "--as-of", "2023-12-31"])
    assert (a.cmd, a.question, a.hops, a.as_of) == ("prepare", "Who sued Acme?", 2, "2023-12-31")
    v = p.parse_args(["verify", "bnd_1", "--draft", "Answer: x [1]", "--objections", "[2] contradicts"])
    assert (v.bundle_id, v.draft, v.draft_file, v.objections) == ("bnd_1", "Answer: x [1]", None, "[2] contradicts")
    assert p.parse_args(["screen", "Acme Ltd"]).name == "Acme Ltd"
    assert p.parse_args(["claim", "Lee is CEO"]).claim == "Lee is CEO"
    assert p.parse_args(["triage", "Beta Corp"]).subject == "Beta Corp"
    for cmd in ("sources", "queue", "audit", "usage"):
        assert p.parse_args([cmd]).cmd == cmd


def test_verify_needs_exactly_one_draft_source() -> None:
    p = cli.build_parser()
    with pytest.raises(SystemExit):
        p.parse_args(["verify", "bnd_1"])
    with pytest.raises(SystemExit):
        p.parse_args(["verify", "bnd_1", "--draft", "a", "--draft-file", "f.txt"])


@pytest.mark.parametrize(
    ("out", "code"),
    [
        ({"execution_directive": "PROCEED_AUTONOMOUSLY"}, 0),
        ({"status": "AUTO_CLEARED_ZERO_TOKEN"}, 0),
        ({"status": "READY_FOR_HOST_SYNTHESIS"}, 0),
        ({"execution_directive": "HALT_FOR_HUMAN_DECISION"}, 2),
        ({"status": "HUMAN_APPROVAL_REQUIRED"}, 2),
        ({"execution_directive": "RETURN_ABSTENTION"}, 3),
        ({"status": "ABSTAINED_INSUFFICIENT_EVIDENCE"}, 3),
        ({"error": "boom", "execution_directive": "HALT_FOR_HUMAN_DECISION"}, 1),
        ({"ok": False, "broken_line": 3}, 1),
        ("not a dict", 1),
    ],
)
def test_exit_code_mapping(out: object, code: int) -> None:
    assert cli.exit_code(out) == code


@pytest.fixture
def state(tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(audit, "AUDIT_PATH", tmp_path / "audit.jsonl")
    monkeypatch.setattr(store, "DB_PATH", tmp_path / "state.db")
    return tmp_path


def test_audit_runs_offline_and_detects_tampering(state, capsys) -> None:  # type: ignore[no-untyped-def]
    assert cli.main(["audit"]) == 0
    assert json.loads(capsys.readouterr().out) == {"ok": True, "records": 0, "head": "GENESIS"}
    audit.append("test.event", "tester", {"x": 1})
    audit.append("test.event", "tester", {"x": 2})
    assert cli.main(["audit"]) == 0
    assert json.loads(capsys.readouterr().out)["records"] == 2
    p = state / "audit.jsonl"
    p.write_text(p.read_text(encoding="utf-8").replace('"x":1', '"x":9'), encoding="utf-8")
    assert cli.main(["audit"]) == 1
    assert json.loads(capsys.readouterr().out)["broken_line"] == 1


def test_usage_and_queue_run_offline_on_temp_state(state, capsys) -> None:  # type: ignore[no-untyped-def]
    s = store.Store(store.DB_PATH)
    s.log_usage("provenant_prepare_evidence", "READY_FOR_HOST_SYNTHESIS", 12.0)
    assert cli.main(["usage"]) == 0
    assert json.loads(capsys.readouterr().out)["total_calls"] == 1
    assert cli.main(["queue"]) == 0
    assert json.loads(capsys.readouterr().out) == {"tickets": []}
    assert (state / "state.db").exists()


def test_missing_draft_file_is_a_json_error(state, capsys, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    from contextlib import asynccontextmanager

    from provenant import mcp_server

    @asynccontextmanager
    async def no_graph(_server):  # type: ignore[no-untyped-def]
        yield None

    monkeypatch.setattr(mcp_server, "_lifespan", no_graph)
    assert cli.main(["verify", "bnd_x", "--draft-file", str(state / "nope.txt")]) == 1
    assert "FileNotFoundError" in json.loads(capsys.readouterr().out)["error"]
