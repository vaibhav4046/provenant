"""The Obsidian vault is safe memory: atomic, idempotent, never overwrites a person's note, strips secrets."""

import json

from provenant import scheduler, vault
from provenant.store import Store


def test_export_is_idempotent_and_never_overwrites_a_human_note(tmp_path):
    st = Store(tmp_path / "s.db")
    tid = st.open_ticket("b1", "HIGH", ["POL-001"], "q -> a", {"question": "Who runs Acme?", "draft": "Lee [1]",
                         "decision": {"escalation_reasons": ["POL-001: lawsuit"]},
                         "edges": [{"src": "person:lee-park", "dst": "organization:acme"}], "records": []})
    v = tmp_path / "vault"
    first = vault.export(st, v)
    assert first["files_written"] >= 2
    assert vault.export(st, v)["files_written"] == 0  # nothing changed, nothing written
    note = v / "Provenant" / "Decisions" / f"{tid}.md"
    assert "[[Lee Park]]" in note.read_text(encoding="utf-8")
    note.write_text("# my own notes now\nkeep this", encoding="utf-8")  # a person took the note over
    st.decide_ticket(tid, "CLOSE_FALSE_POSITIVE", "analyst", "checked by a person")
    vault.export(st, v)
    assert "keep this" in note.read_text(encoding="utf-8")


def test_remember_removes_secrets_and_never_clobbers(tmp_path):
    v = tmp_path / "vault"
    a = vault.remember("Vendor note", "Key is gsk_abcdefghijklmnop and Acme is late.", vault=v)
    b = vault.remember("Vendor note", "second note", vault=v)
    assert a["note"] != b["note"]
    text = (v / a["note"]).read_text(encoding="utf-8")
    assert "gsk_abcdefghijklmnop" not in text and "[REDACTED]" in text
    assert vault.memory_fingerprint(v) != ""


def test_scheduler_pause_run_and_state_survive_a_torn_file(tmp_path):
    cfg, state = tmp_path / "c.json", tmp_path / "s.json"
    cfg.write_text(json.dumps([{"id": "j", "name": "Job", "what": "w", "every_minutes": 5,
                                "command": ["{python}", "-c", "print('hi')"], "timeout_s": 30}]), encoding="utf-8")
    state.write_bytes(b"\x00" * 50)  # torn by a hard stop
    assert scheduler.overview(cfg, state)[0]["last_status"] == "never"
    assert scheduler.set_enabled("j", False, cfg, state) is False
    assert scheduler.tick(cfg, state) == []  # paused jobs never start
    entry = scheduler.run_job("j", cfg, state)
    assert entry["last_status"] == "ok" and "hi" in entry["last_output"]
    assert scheduler.overview(cfg, state)[0]["last_run"]
