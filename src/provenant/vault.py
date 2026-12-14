"""An Obsidian vault as Provenant's persistent, asynchronous memory.

Two directions, both safe to run at any time and from any process:

  OUT  Provenant writes what it did as plain markdown: one note per decision, one note per day of audit records,
       the lessons file and an index. Notes carry `provenant_managed: true`. Wiki-links join them to the entities in
       the evidence, so Obsidian's graph view shows how decisions connect.
  IN   Notes in the vault's Memory/ folder (yours, or written by an AI through provenant_remember) are read back
       into the graph's memory namespace by memory.run_sync. Nothing outside Memory/ is ever read back, so the
       decision notes do not become evidence for later answers.

Memory is per person (tenant): Memory/<tenant>/ holds one person's notes; loose notes in Memory/ and
Memory/default/ belong to "default". Each tenant is read back into its own graph namespace, so two people never see
each other's notes.

A note without `provenant_managed: true` is never overwritten. Writes are atomic. A run changes nothing when
nothing changed.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from . import audit, preference_logger
from .config import ROOT
from .harness import redact
from .store import Store, clean_tenant, current_tenant

MARK = "provenant_managed: true"
MAX_NOTE_CHARS = 20_000
_SLUG = re.compile(r"[^A-Za-z0-9._ -]+")

CORE_PLUGINS = [
    "file-explorer",
    "global-search",
    "graph",
    "backlink",
    "outgoing-link",
    "tag-pane",
    "page-preview",
    "daily-notes",
    "templates",
    "outline",
    "word-count",
]
GRAPH = {
    "colorGroups": [
        {"query": "path:Provenant/Decisions", "color": {"a": 1, "rgb": 3900150}},
        {"query": "path:Memory", "color": {"a": 1, "rgb": 16119285}},
        {"query": "tag:#critical", "color": {"a": 1, "rgb": 15680580}},
    ],
    "showOrphans": False,
}


def vault_path() -> Path:
    return Path(os.environ.get("PROVENANT_VAULT") or ROOT.parent / "provenant-vault")


def _write(path: Path, text: str, managed: bool = True) -> bool:
    """Atomic write. Returns True if the file changed. Never overwrites a note a person has taken over."""
    if path.exists():
        old = path.read_text(encoding="utf-8", errors="replace")
        if old == text or (managed and MARK not in old[:400]):
            return False
    path.parent.mkdir(parents=True, exist_ok=True)
    tmp = path.with_suffix(path.suffix + ".tmp")
    tmp.write_text(text, encoding="utf-8")
    tmp.replace(path)
    return True


def ensure(vault: Path | None = None) -> Path:
    v = vault or vault_path()
    for d in ("Memory", "Inbox", "Templates", "Provenant/Decisions", "Provenant/Audit", ".obsidian", ".provenant"):
        (v / d).mkdir(parents=True, exist_ok=True)
    _write(
        v / ".obsidian" / "app.json",
        json.dumps({"newFileLocation": "folder", "newFileFolderPath": "Memory", "alwaysUpdateLinks": True}, indent=1),
        managed=False,
    )
    _write(v / ".obsidian" / "core-plugins.json", json.dumps(CORE_PLUGINS, indent=1), managed=False)
    _write(v / ".obsidian" / "graph.json", json.dumps(GRAPH, indent=1), managed=False)
    _write(
        v / "Templates" / "Memory note.md",
        "---\nsource: me\n---\n# {{title}}\n\nWrite what Provenant should remember.\n"
        "Link people and companies like [[this]].\n",
        managed=False,
    )
    _write(
        v / "Home.md",
        f"---\n{MARK}\n---\n# Provenant memory\n\n"
        "- [[Provenant/Index]]: every decision and audit day, written by Provenant.\n"
        "- `Memory/`: your notes. Provenant reads them back as memory. An AI can add notes here too.\n"
        "- `Inbox/`: scratch space. Provenant never reads it.\n"
        "- [[Provenant/Lessons]]: mistakes that reviewers corrected.\n",
    )
    return v


def _entities(edges: list[dict[str, Any]]) -> list[str]:
    names: dict[str, None] = {}
    for e in edges:
        for k in ("src", "dst"):
            raw = str(e.get(k) or "")
            if ":" in raw:
                names[raw.split(":", 1)[1].replace("-", " ").title()] = None
    return [n for n in names if 2 < len(n) < 60 and not re.match(r"(?i)^doc [0-9a-f]{8,}", n)][:12]


def _clean(text: Any, n: int = 400) -> str:
    return redact(str(text or "")).replace("\r", " ").replace("\n", " ")[:n]


def _decision_note(t: dict[str, Any]) -> str:
    d = t["data"]
    day = datetime.fromtimestamp(t["created"], UTC).strftime("%Y-%m-%d")
    risk = str(t["risk_tier"]).lower()
    rules = ", ".join(t["rules"]) or "none"
    lines = [
        "---",
        MARK,
        "type: decision",
        f"id: {t['id']}",
        f"tenant: {t['data'].get('tenant') or 'default'}",
        f"status: {t['status']}",
        f"risk: {t['risk_tier']}",
        f"rules: [{rules}]",
        f"created: {day}",
        f"tags: [decision, {risk}]",
        "---",
        f"# {t['id']}: {_clean(t['summary'], 90)}",
        "",
        f"**Question:** {_clean(d.get('question'))}",
        "",
        f"**Draft answer:** {_clean(d.get('draft'), 600)}",
        "",
        f"**Why it needs a person:** {_clean('; '.join(d.get('decision', {}).get('escalation_reasons', [])), 700)}",
        "",
    ]
    if t["status"] != "PENDING":
        lines += [
            f"**Outcome:** {t['disposition']} by {t['reviewer'] or 'a person'}.",
            f"**Reason given:** {_clean(t['rationale'], 600)}",
            "",
        ]
    ents = _entities(d.get("edges", []))
    if ents:
        lines += ["**Connected to:** " + ", ".join(f"[[{e}]]" for e in ents), ""]
    recs = d.get("records", [])[:6]
    if recs:
        lines += ["**Evidence**", *[f"- [{r.get('n')}] {_clean(r.get('text'), 200)}" for r in recs], ""]
    lines += [f"Audit day: [[Provenant/Audit/{day}]]", ""]
    return "\n".join(lines)


def _audit_notes(vault: Path) -> int:
    path = audit.AUDIT_PATH
    if not path.exists():
        return 0
    days: dict[str, list[dict[str, Any]]] = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
        except ValueError:
            continue
        days.setdefault(str(r.get("timestamp_utc", ""))[:10] or "unknown", []).append(r)
    ok = bool(audit.verify().get("ok"))
    changed = 0
    for day, recs in days.items():
        rows = [
            f"| {r.get('seq')} | {str(r.get('timestamp_utc', ''))[11:19]} | {r.get('event_type')} | "
            f"{_clean(r.get('actor'), 30)} | `{str(r.get('record_hash', ''))[:12]}` |"
            for r in recs
        ]
        text = "\n".join(
            [
                "---",
                MARK,
                "type: audit-day",
                f"date: {day}",
                "tags: [audit]",
                "---",
                f"# Audit records for {day}",
                "",
                f"Chain check at export time: **{'intact' if ok else 'BROKEN'}**. Each hash joins the one before it.",
                "",
                "| # | time (UTC) | event | actor | hash |",
                "|---|---|---|---|---|",
                *rows,
                "",
            ]
        )
        changed += _write(vault / "Provenant" / "Audit" / f"{day}.md", text)
    return changed


def export(store: Store | None = None, vault: Path | None = None) -> dict[str, Any]:
    """Write decisions, audit days, lessons and the index. Returns counts of files written."""
    v = ensure(vault)
    st = store or Store()
    rows = st._x("SELECT * FROM tickets ORDER BY created")
    tickets = [{**dict(r), "rules": json.loads(r["rules"]), "data": json.loads(r["data"])} for r in rows]
    changed = sum(
        _write(v / "Provenant" / "Decisions" / f"{t['id']}.md", _decision_note(t))
        for t in tickets
        if t["status"] != "VOID"
    )
    changed += _audit_notes(v)
    lessons = ROOT / "skill" / "provenant" / "LESSONS.md"
    if lessons.exists():
        changed += _write(v / "Provenant" / "Lessons.md", f"---\n{MARK}\n---\n" + lessons.read_text(encoding="utf-8"))
    pending = [t for t in tickets if t["status"] == "PENDING"]
    decided = [t for t in tickets if t["status"] == "DECIDED"]
    index = [
        "---",
        MARK,
        "tags: [index]",
        "---",
        "# Provenant index",
        "",
        f"- Waiting for a person: **{len(pending)}**",
        f"- Decided: **{len(decided)}**",
        f"- Preference pairs saved for later training: **{preference_logger.stats()['pairs']}**",
        "",
        "## Waiting for a person",
        *[f"- [[Provenant/Decisions/{t['id']}|{t['id']}]] {_clean(t['summary'], 80)}" for t in pending[-30:]],
        "",
        "## Decided",
        *[f"- [[Provenant/Decisions/{t['id']}|{t['id']}]] {t['disposition']}" for t in decided[-30:]],
        "",
    ]
    changed += _write(v / "Provenant" / "Index.md", "\n".join(index))
    return {"vault": str(v), "decisions": len(tickets), "files_written": changed}


def memory_ns(base: str, tenant: str) -> str:
    """Graph namespace for one tenant's memory. "default" keeps the old <base>-memory name."""
    return f"{base}-memory" if tenant == "default" else f"{base}-memory-{tenant}"


def tenant_dirs(vault: Path | None = None) -> list[str]:
    """Tenant folders in Memory/ (folder names that are already valid ids). "default" is always listed."""
    mem = (vault or vault_path()) / "Memory"
    found = {d.name for d in mem.iterdir() if d.is_dir() and clean_tenant(d.name) == d.name} if mem.is_dir() else set()
    return sorted(found | {"default"})


def memory_files(vault: Path | None, tenant: str | None = None) -> list[Path]:
    """Note files of one tenant, or of the whole Memory/ folder when tenant is None."""
    mem = (vault or vault_path()) / "Memory"
    if not mem.is_dir():
        return []
    others = {t for t in tenant_dirs(vault) if t != "default"}
    files = [p for p in sorted(mem.rglob("*.md")) if p.is_file()]
    if tenant is None:
        return files
    top = lambda p: p.relative_to(mem).parts[0] if len(p.relative_to(mem).parts) > 1 else ""  # noqa: E731
    return [p for p in files if (top(p) == tenant if tenant != "default" else top(p) not in others)]


def memory_source(vault: Path, tenant: str) -> tuple[Path, tuple[str, ...]]:
    """(folder, sub-folders to skip) for memory.run_sync. The default tenant skips every other tenant's folder."""
    mem = vault / "Memory"
    if tenant != "default":
        return mem / tenant, ()
    return mem, tuple(t for t in tenant_dirs(vault) if t != "default")


def remember(title: str, markdown: str, source: str = "ai", vault: Path | None = None,
             tenant: str | None = None) -> dict[str, Any]:
    """Save a note into Memory/<tenant>/ for the next sync to read back. Secrets are removed; 20,000 chars at most."""
    v = ensure(vault)
    who = clean_tenant(tenant) if tenant else current_tenant()
    slug = _SLUG.sub("", title).strip(" .")[:80] or "note"
    body = redact(markdown)[:MAX_NOTE_CHARS]
    if not body.strip():
        raise ValueError("note is empty")
    folder = v / "Memory" / who
    path = folder / f"{slug}.md"
    n = 2
    while path.exists():
        path = folder / f"{slug} ({n}).md"
        n += 1
    stamp = datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ")
    _write(path, f"---\nsource: {source}\nwritten: {stamp}\n---\n# {title[:120]}\n\n{body}\n", managed=False)
    return {
        "note": str(path.relative_to(v)),
        "tenant": who,
        "chars": len(body),
        "next": "read back into memory by the next vault sync",
    }


def memory_fingerprint(vault: Path | None = None, tenant: str | None = None) -> str:
    v = vault or vault_path()
    h = hashlib.sha256()
    for p in memory_files(v, tenant):
        s = p.stat()
        h.update(f"{p.relative_to(v)}:{s.st_size}:{int(s.st_mtime)}".encode())
    return h.hexdigest()
