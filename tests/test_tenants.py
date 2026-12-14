"""Per-user memory and queues without sign-in: two tenants never see each other's notes or tickets."""

from __future__ import annotations

import importlib.util
import json
from pathlib import Path

import pytest
from fastapi.testclient import TestClient

from provenant import audit, memory, preference_logger, vault
from provenant.api import server
from provenant.harness import Harness
from provenant.store import Store, clean_tenant, current_tenant, use_tenant
from tests.fakes import FakeSystem

ROOT = Path(__file__).resolve().parents[1]


@pytest.fixture(autouse=True)
def _reset_tenant(monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.delenv("PROVENANT_USER", raising=False)
    use_tenant(None)
    yield
    use_tenant(None)


@pytest.fixture
def api(tmp_path, monkeypatch):  # type: ignore[no-untyped-def]
    monkeypatch.setattr(audit, "AUDIT_PATH", tmp_path / "audit.jsonl")
    monkeypatch.setenv("PROVENANT_VAULT", str(tmp_path / "vault"))
    h = Harness(FakeSystem(), store=Store(tmp_path / "state.db"))  # type: ignore[arg-type]
    monkeypatch.setitem(server.STATE, "harness", h)
    server._TTL.clear()
    return TestClient(server.app), h


def test_tenant_ids_are_sanitised() -> None:
    assert clean_tenant("Alice") == "alice"
    assert clean_tenant("../../etc/passwd") == "etcpasswd"
    assert clean_tenant("a b/c\\d") == "abcd"
    assert clean_tenant("") == "default" and clean_tenant(None) == "default" and clean_tenant("!!!") == "default"
    assert clean_tenant("x" * 80) == "x" * 40
    assert clean_tenant("ok_name-2") == "ok_name-2"


def test_tenant_comes_from_env_then_a_bound_value(monkeypatch) -> None:  # type: ignore[no-untyped-def]
    assert current_tenant() == "default"
    monkeypatch.setenv("PROVENANT_USER", "Dana")
    assert current_tenant() == "dana"
    use_tenant("erin")
    assert current_tenant() == "erin"


def test_two_tenants_never_see_each_others_tickets(api) -> None:  # type: ignore[no-untyped-def]
    c, h = api
    for who in ("alice", "bob"):
        r = c.post("/api/triage", json={"subject": "Acme lawsuit", "mode": "turbo"}, headers={"X-Provenant-User": who})
        assert r.json()["ticket_id"]
    c.post("/api/triage", json={"subject": "Acme lawsuit"}, headers={"X-Provenant-User": "../Bob!!"})  # sanitised
    a = c.get("/api/decisions?tenant=alice").json()
    b = c.get("/api/decisions?tenant=bob").json()
    assert a["total"] == 1 and {t["tenant"] for t in a["items"]} == {"alice"}
    assert b["total"] == 2 and {t["tenant"] for t in b["items"]} == {"bob"}  # "../Bob!!" became "bob"
    assert c.get("/api/decisions").json()["total"] == 3  # no ?tenant= means everyone
    got = {t["id"]: t["waiting"] for t in c.get("/api/tenants").json()["tenants"]}
    assert got == {"alice": 1, "bob": 2, "default": 0}
    assert c.get("/api/memory?tenant=alice").json()["namespaces"]["tickets"] == 1


def test_usage_audit_and_preference_pair_carry_the_tenant(api) -> None:  # type: ignore[no-untyped-def]
    c, h = api
    tid = c.post("/api/triage", json={"subject": "Acme lawsuit"}, headers={"X-Provenant-User": "alice"}).json()[
        "ticket_id"]
    assert h.store._x("SELECT DISTINCT tenant FROM usage")[0]["tenant"] == "alice"
    h.store._x("UPDATE tickets SET data=json_set(data,'$.draft','Acme was sued [1].') WHERE id=?", (tid,))
    h.record_disposition(tid, "APPROVE_RELEASE", "a.reviewer", "Checked the draft by hand.", True)
    recs = [json.loads(x) for x in audit.AUDIT_PATH.read_text(encoding="utf-8").splitlines()]
    assert all(r["payload"].get("tenant") == "alice" for r in recs if r["event_type"] in ("ticket.disposed",))
    assert {p["tenant_id"] for p in preference_logger.read_pairs()[0]} == {"alice"}
    assert audit.verify()["ok"] is True


def test_remember_writes_into_the_tenants_folder_and_files_stay_apart(tmp_path) -> None:  # type: ignore[no-untyped-def]
    v = tmp_path / "vault"
    a = vault.remember("Plan", "alice note", vault=v, tenant="Alice")
    b = vault.remember("Plan", "bob note", vault=v, tenant="bob")
    d = vault.remember("Plan", "default note", vault=v)
    assert a["note"].replace("\\", "/") == "Memory/alice/Plan.md"
    assert b["note"].replace("\\", "/") == "Memory/bob/Plan.md"
    (v / "Memory" / "loose.md").write_text("a loose note", encoding="utf-8")
    names = lambda t: sorted(p.name for p in vault.memory_files(v, t))  # noqa: E731
    assert names("alice") == ["Plan.md"] and names("bob") == ["Plan.md"]
    assert names("default") == ["Plan.md", "loose.md"] and d["tenant"] == "default"
    assert vault.tenant_dirs(v) == ["alice", "bob", "default"]
    before = vault.memory_fingerprint(v, "bob")
    vault.remember("More", "alice again", vault=v, tenant="alice")
    assert vault.memory_fingerprint(v, "bob") == before  # alice's change does not touch bob's fingerprint
    assert vault.memory_ns("hdb", "default") == "hdb-memory" and vault.memory_ns("hdb", "bob") == "hdb-memory-bob"


async def test_each_tenant_is_read_into_its_own_namespace_even_with_identical_text(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    loaded: list[tuple[str, list[str]]] = []

    async def fake_load(arts, ns):  # type: ignore[no-untyped-def]
        loaded.append((ns, sorted(a.body for a in arts)))
        return {"loaded": len(arts), "namespace": ns}

    monkeypatch.setattr(memory, "_load_into_hydradb", fake_load)
    v, st = tmp_path / "vault", Store(tmp_path / "s.db")
    vault.remember("Same", "shared text", vault=v, tenant="alice")
    vault.remember("Same", "shared text", vault=v, tenant="bob")
    vault.remember("Alice only", "alice secret plan", vault=v, tenant="alice")
    (v / "Memory" / "loose.md").write_text("default text", encoding="utf-8")
    for t in vault.tenant_dirs(v):
        folder, skip = vault.memory_source(v, t)
        use_tenant(t)
        await memory.run_sync(st, "obsidian_folder", str(folder), vault.memory_ns("hdb", t), skip_dirs=skip)
    by_ns = dict(loaded)
    assert set(by_ns) == {"hdb-memory", "hdb-memory-alice", "hdb-memory-bob"}
    assert not any("alice" in b or "shared" in b for b in by_ns["hdb-memory"])  # default never gets a tenant's note
    assert len(by_ns["hdb-memory-alice"]) == 2 and len(by_ns["hdb-memory-bob"]) == 1
    assert "shared text" in by_ns["hdb-memory-bob"][0]
    assert not any("alice secret" in b for b in by_ns["hdb-memory-bob"])
    assert {d["tenant"] for d in st.memory_docs()} == {"default", "alice", "bob"}
    assert len(st.memory_docs("alice")) == 2


def test_vault_sync_pass_imports_each_tenant_and_the_decision_note_names_its_tenant(tmp_path, monkeypatch) -> None:  # type: ignore[no-untyped-def]
    seen: list[str] = []

    async def fake_load(arts, ns):  # type: ignore[no-untyped-def]
        seen.append(ns)
        return {"loaded": len(arts), "namespace": ns}

    spec = importlib.util.spec_from_file_location("vault_sync_under_test", ROOT / "scripts" / "vault_sync.py")
    vs = importlib.util.module_from_spec(spec)  # type: ignore[arg-type]
    spec.loader.exec_module(vs)  # type: ignore[union-attr]
    st = Store(tmp_path / "s.db")
    monkeypatch.setattr(memory, "_load_into_hydradb", fake_load)
    monkeypatch.setattr(vs, "Store", lambda: st)
    monkeypatch.setattr(vault, "Store", lambda: st)
    monkeypatch.setattr(audit, "AUDIT_PATH", tmp_path / "audit.jsonl")
    monkeypatch.setenv("PROVENANT_VAULT", str(tmp_path / "vault"))
    v = tmp_path / "vault"
    vault.remember("A", "alice note", vault=v, tenant="alice")
    vault.remember("D", "default note", vault=v)
    use_tenant("alice")
    tid = st.open_ticket(None, "HIGH", ["POL-001"], "q -> a", {"question": "q", "draft": "d"})
    use_tenant(None)
    out = vs.one_pass()
    assert any(n.endswith("-memory") for n in seen) and any(n.endswith("-memory-alice") for n in seen)
    assert out["memory_in"]["new_notes"] == 1 and out["tenants"]["alice"]["new_notes"] == 1
    assert "tenant: alice" in (v / "Provenant" / "Decisions" / f"{tid}.md").read_text(encoding="utf-8")
    state = json.loads((v / ".provenant" / "state.json").read_text(encoding="utf-8"))
    assert state["needs_attention"] is False and state["last_pass"]
    seen.clear()
    assert vs.one_pass()["memory_in"]["note"] == "Memory folder unchanged" and seen == []


def test_unified_memory_view_merges_vault_and_graph_notes(api) -> None:  # type: ignore[no-untyped-def]
    c, h = api
    v = vault.vault_path()
    r0 = c.get("/api/memory/unified").json()
    assert r0["notes"] == [] and r0["sync"]["last_pass"] is None and r0["sync"]["needs_attention"] is False
    vault.remember("Mine", "alice note", vault=v, tenant="alice")
    h.store.add_memory_doc("github", "https://github.com/o/r/README.md", "README", "repo readme text")
    (v / ".provenant").mkdir(exist_ok=True)
    (v / ".provenant" / "state.json").write_text(json.dumps(
        {"last_pass": "2026-12-14T10:00:00Z", "needs_attention": True, "detail": "memory import needs attention"}),
        encoding="utf-8")
    r = c.get("/api/memory/unified").json()
    by_title = {n["title"]: n for n in r["notes"]}
    assert by_title["Mine"]["source"] == "vault" and by_title["Mine"]["tenant"] == "alice"
    assert by_title["Mine"]["chars"] > 0 and by_title["Mine"]["updated"].endswith("Z")
    assert by_title["README"]["source"] == "graph" and by_title["README"]["tenant"] == "default"
    assert r["sync"] == {"last_pass": "2026-12-14T10:00:00Z", "needs_attention": True,
                         "detail": "memory import needs attention"}
