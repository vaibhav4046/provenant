"""Persistent memory: sync an Obsidian vault, a GitHub repo's docs, or a policy file into Provenant.

Notes go into the HydraDB namespace `<namespace>-memory` with the same $0 spaCy extraction the corpus uses, so the
host AI gets graph-backed, cited memory next to the corpus. Every note is SHA-256 deduplicated: a re-sync of the
same folder writes nothing. Runs as a background job; poll `memory_jobs()`.
"""

from __future__ import annotations

import asyncio
import hashlib
import json
import re
import urllib.request
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .dataset import Article
from .store import Store

MAX_FILES = 2000
MAX_FILE_BYTES = 200_000
ALLOWED_SUFFIXES = {".md", ".txt", ".json"}
_WIKILINK = re.compile(r"\[\[([^\]|#]+)(?:[#|][^\]]*)?\]\]")
_FRONT = re.compile(r"^---\s*\n(.*?)\n---\s*\n", re.S)
_GH = re.compile(r"^https://github\.com/([A-Za-z0-9_.-]+)/([A-Za-z0-9_.-]+?)(?:\.git)?/?$")


class MemoryError_(ValueError):
    pass


def parse_note(text: str) -> dict[str, Any]:
    tags: list[str] = []
    body = text
    if m := _FRONT.match(text):
        body = text[m.end() :]
        for line in m.group(1).splitlines():
            if line.lower().startswith("tags:"):
                tags += [t.strip(" []#'\"") for t in line.split(":", 1)[1].split(",") if t.strip(" []#'\"")]
    tags += re.findall(r"(?<!\w)#([A-Za-z][\w/-]{1,40})", body)
    return {"body": body.strip(), "tags": sorted(set(tags)), "links": sorted(set(_WIKILINK.findall(body)))}


def _read_folder(folder: Path, skip_dirs: tuple[str, ...] = ()) -> list[tuple[str, str, float]]:
    if not folder.is_dir():
        raise MemoryError_(f"not a folder: {folder}")
    out = []
    for p in sorted(folder.rglob("*")):
        if len(out) >= MAX_FILES:
            break
        hidden = ".obsidian" in p.parts or ".git" in p.parts or p.relative_to(folder).parts[0] in skip_dirs
        if p.is_file() and p.suffix.lower() in {".md", ".txt"} and not hidden and p.stat().st_size <= MAX_FILE_BYTES:
            out.append((str(p), p.read_text(encoding="utf-8", errors="replace"), p.stat().st_mtime))
    return out


def _fetch(url: str) -> str:
    req = urllib.request.Request(url, headers={"User-Agent": "provenant-memory-sync"})
    with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 - fixed https hosts only
        return r.read(MAX_FILE_BYTES + 1).decode("utf-8", errors="replace")[:MAX_FILE_BYTES]


def _read_github(target: str) -> list[tuple[str, str, float]]:
    p = Path(target)
    if p.exists():  # local clone: README + docs/
        files = [f for f in [p / "README.md", *sorted((p / "docs").rglob("*.md"))] if f.is_file()]
        return [
            (str(f), f.read_text(encoding="utf-8", errors="replace"), f.stat().st_mtime)
            for f in files[:MAX_FILES]
            if f.stat().st_size <= MAX_FILE_BYTES
        ]
    m = _GH.match(target.strip())
    if not m:
        raise MemoryError_("github target must be a local repo path or https://github.com/<owner>/<repo>")
    owner, repo = m.groups()
    now = datetime.now(UTC).timestamp()
    out = [(f"{target}/README.md", _fetch(f"https://raw.githubusercontent.com/{owner}/{repo}/HEAD/README.md"), now)]
    try:
        listing = json.loads(_fetch(f"https://api.github.com/repos/{owner}/{repo}/contents/docs"))
        for item in listing[:50]:
            if (
                isinstance(item, dict)
                and str(item.get("name", "")).endswith(".md")
                and item.get("download_url", "").startswith("https://raw.githubusercontent.com/")
            ):
                out.append((item["html_url"], _fetch(item["download_url"]), now))
    except Exception:  # noqa: BLE001 - a repo without docs/ is fine
        pass
    return out


def to_article(source: str, path: str, text: str, mtime: float) -> Article:
    note = parse_note(text)
    sha = hashlib.sha256(text.encode("utf-8")).hexdigest()
    title = Path(path).stem if "/" not in path or Path(path).suffix else path.rsplit("/", 1)[-1]
    extra = ""
    if note["links"]:
        extra += "\n\nLinked notes: " + ", ".join(note["links"])
    if note["tags"]:
        extra += "\nTags: " + ", ".join(note["tags"])
    return Article(
        doc_id=f"mem-{sha[:16]}",
        url=path if path.startswith("http") else Path(path).as_uri(),
        title=title[:200],
        source=source,
        author="",
        category="memory",
        published_at=datetime.fromtimestamp(mtime, UTC),
        published_at_ok=True,
        body=(note["body"] + extra)[:MAX_FILE_BYTES],
        raw_body_sha256=sha,
    )


async def _load_into_hydradb(articles: list[Article], namespace: str) -> dict[str, Any]:
    from .extraction import SpacyExtractor
    from .graph_store import build_name_index, open_graph
    from .ingestion import build_facts

    ext = SpacyExtractor()
    loaded = 0
    async with open_graph(namespace) as graph:
        for art in articles:
            extraction, _ = await ext.extract(art)
            facts, _rej = build_facts(art, extraction)
            await graph.insert.text(
                art.text,
                source_id=art.doc_id,
                event_time=art.published_at,
                metadata={
                    "url": art.url,
                    "title": art.title,
                    "source": art.source,
                    "published_at": art.published_at.isoformat(),
                    "category": "memory",
                },
                facts=facts,
            )
            loaded += 1
        if loaded:
            await build_name_index(graph)
    return {"loaded": loaded, "namespace": namespace}


async def run_sync(
    store: Store, source_type: str, target: str, namespace: str, harness: Any = None, skip_dirs: tuple[str, ...] = ()
) -> dict[str, Any]:
    if source_type == "obsidian_folder":
        files, source = _read_folder(Path(target).expanduser(), skip_dirs), "obsidian"
    elif source_type == "github_repo":
        files, source = await asyncio.to_thread(_read_github, target), "github"
    elif source_type == "policy_file":
        p = Path(target).expanduser()
        if p.suffix.lower() not in {".md", ".txt"}:
            raise MemoryError_("policy file must be .md or .txt")
        if not p.is_file() or p.stat().st_size > 100_000:
            raise MemoryError_("policy file missing or over 100 KB")
        if harness is None:
            raise MemoryError_("policy sync needs the harness")
        return harness.ingest_policy(p.read_text(encoding="utf-8"), p.name, actor="memory_sync")
    else:
        raise MemoryError_("source_type must be obsidian_folder, github_repo or policy_file")
    new, seen = [], set()
    for path, text, mtime in files:
        if text in seen or store.has_memory_doc(text):
            continue
        seen.add(text)
        new.append((to_article(source, path, text, mtime), path, text))
    graph = (
        await _load_into_hydradb([a for a, _, _ in new], namespace) if new else {"loaded": 0, "namespace": namespace}
    )
    for art, path, text in new:  # mark seen only after HydraDB accepted them, so a failed load can be retried
        store.add_memory_doc(source, path, art.title, text)
    if new:
        store.bump("corpus")
    return {
        "source": source,
        "files_seen": len(files),
        "new_notes": len(new),
        "duplicates_skipped": len(files) - len(new),
        "hydradb": graph,
        "corpus_epoch": store.epoch("corpus"),
    }


def start_sync(store: Store, source_type: str, target: str, namespace: str, harness: Any = None) -> str:
    """Start a background sync job; returns the job id immediately."""
    jid = store.job(source_type, target)

    async def _run() -> None:
        try:
            store.finish_job(jid, "DONE", await run_sync(store, source_type, target, namespace, harness))
        except Exception as exc:  # noqa: BLE001 - job failures are reported, never raised into the caller
            store.finish_job(jid, "FAILED", {"error": f"{type(exc).__name__}: {str(exc)[:300]}"})

    _TASKS.add(t := asyncio.get_running_loop().create_task(_run()))
    t.add_done_callback(_TASKS.discard)
    return jid


_TASKS: set[asyncio.Task[None]] = set()
