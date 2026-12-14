"""Scheduled watchlist sweep: re-screen every watched name, report only what is NEW since the last run.

  python scripts/watchlist_sweep.py [--watchlist config/watchlist.example.txt] [--mode turbo]

Per name: harness triage_alert on the news graph (POL-001..005 adverse rules, superseded facts) plus a sanctions
screen (namespace `sanctions`, persons and organisations only). Findings are diffed against
artifacts/sweeps/last.json; new ones go to
artifacts/sweeps/<UTC>.md/.json, NEW HIGH/CRITICAL findings open a Decision Inbox ticket, and every run appends a
hash-chained audit record. Exit code: 0 = nothing new, 2 = new findings, 1 = could not run.
Read-only against HydraDB; 0 LLM calls. Scheduling: docs/SCHEDULING.md.
"""

from __future__ import annotations

import argparse
import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

from provenant.config import ROOT

SWEEP_DIR = ROOT / "artifacts" / "sweeps"
HIGH = frozenset({"HIGH", "CRITICAL"})


def read_watchlist(path: Path) -> list[str]:
    names = []
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.split("#", 1)[0].strip()
        if line and line not in names:
            names.append(line[:300])
    return names


def failed_closed(triage: dict[str, Any] | None) -> bool:
    """POL-006 alone = the graph check itself errored (e.g. a timeout) and governance failed closed: not a finding."""
    return bool(triage) and triage.get("triggered_rules") == ["POL-006"]  # type: ignore[union-attr]


def findings_for(name: str, triage: dict[str, Any] | None, screen: dict[str, Any] | None) -> list[dict[str, Any]]:
    """Flatten one name's results into findings with a stable key (what the diff compares)."""
    out: list[dict[str, Any]] = []
    if triage and triage.get("status") == "HUMAN_APPROVAL_REQUIRED":
        for rule in triage.get("triggered_rules", []):
            out.append({"key": f"{name}|graph|{rule}", "name": name, "kind": "graph_adverse_rule", "detail": rule,
                        "tier": triage.get("risk_tier", "HIGH"), "bundle_id": triage.get("bundle_id")})
    for alert in (triage or {}).get("temporal_alerts", []):
        out.append({"key": f"{name}|superseded|{alert}", "name": name, "kind": "superseded_fact", "detail": alert,
                    "tier": "HIGH", "bundle_id": (triage or {}).get("bundle_id")})
    for m in (screen or {}).get("matches", []):
        if m.get("strong_match"):
            out.append({"key": f"{name}|sanctions|{m['entity_id']}", "name": name, "kind": "sanctions_match",
                        "detail": f"{m['name']} ({m['score']}): {'; '.join(m['lists'])}", "tier": "CRITICAL",
                        "why": m.get("why")})
    return out


def diff(previous: list[dict[str, Any]], current: list[dict[str, Any]]) -> dict[str, list[dict[str, Any]]]:
    """New = in current, not in previous (by key). Resolved = in previous, gone now."""
    prev_keys = {f["key"] for f in previous}
    cur_keys = {f["key"] for f in current}
    return {
        "new": [f for f in current if f["key"] not in prev_keys],
        "resolved": [f for f in previous if f["key"] not in cur_keys],
    }


def render_md(stamp: str, names: list[str], current: list[dict], d: dict[str, list[dict]], errors: list[str]) -> str:
    lines = [f"# Watchlist sweep {stamp}", "", f"- names screened: {len(names)}", f"- findings now: {len(current)}",
             f"- NEW since last run: {len(d['new'])}", f"- resolved since last run: {len(d['resolved'])}",
             f"- errors: {len(errors)}", "", "## New findings", ""]
    lines += [f"- **{f['tier']}** {f['name']}: {f['kind']} {f['detail']}"
              + (f" (ticket {f['ticket_id']})" if f.get("ticket_id") else "") for f in d["new"]] or ["(none)"]
    lines += ["", "## Resolved", ""] + ([f"- {f['name']}: {f['kind']} {f['detail']}" for f in d["resolved"]]
                                        or ["(none)"])
    if errors:
        lines += ["", "## Errors", ""] + [f"- {e}" for e in errors]
    lines += ["", "Graph: MultiHop-RAG news graph. Sanctions: OpenSanctions (CC BY-NC 4.0). 0 LLM calls.", ""]
    return "\n".join(lines)


async def run(watchlist: Path, mode: str) -> int:
    from provenant import audit
    from provenant.factory import build_systems
    from provenant.graph_store import make_store, open_graph
    from provenant.harness import Harness
    from provenant.retriever import ProvenantSystem
    from provenant.screening import PARTY_SCHEMAS, screen

    names = read_watchlist(watchlist)
    current: list[dict[str, Any]] = []
    errors: list[str] = []
    errored: set[str] = set()
    t0 = time.perf_counter()
    async with open_graph() as graph:
        built, _ = build_systems(["provenant_hydradb"], graph=graph)
        system = built["provenant_hydradb"]
        assert isinstance(system, ProvenantSystem)
        h = Harness(system)
        sstore = make_store()
        try:
            for name in names:
                tri = scr = None
                try:
                    tri = await h.triage_alert(name, mode=mode, open_ticket=False)
                    if failed_closed(tri):
                        errors.append(f"{name}: graph check failed closed (POL-006), bundle {tri['bundle_id']}")
                        errored.add(name)
                        tri = None
                except Exception as exc:  # noqa: BLE001 - one bad name must not stop the sweep
                    errors.append(f"{name}: triage {type(exc).__name__}")
                    errored.add(name)
                try:
                    scr = await screen(name, 5, sstore, PARTY_SCHEMAS)
                except Exception as exc:  # noqa: BLE001
                    errors.append(f"{name}: screen {type(exc).__name__}")
                    errored.add(name)
                current.extend(findings_for(name, tri, scr))
        finally:
            await sstore.close()
        last = SWEEP_DIR / "last.json"
        previous = json.loads(last.read_text(encoding="utf-8"))["findings"] if last.exists() else []
        # a name that errored keeps its previous findings: no false "resolved" now, no duplicate "new" next run
        carried = [f for f in previous if f["name"] in errored]
        d = diff([f for f in previous if f["name"] not in errored], current)
        for f in d["new"]:
            if f["tier"] in HIGH:
                f["ticket_id"] = h.store.open_ticket(f.get("bundle_id"), f["tier"], [f["kind"]],
                                                     f"Watchlist: {f['name']} {f['kind']} {f['detail']}"[:500], f)
    stamp = time.strftime("%Y%m%dT%H%M%SZ", time.gmtime())
    rep = {"run_utc": stamp, "watchlist": str(watchlist), "names": names, "seconds": round(time.perf_counter() - t0, 1),
           "findings": current + carried, "new": d["new"], "resolved": d["resolved"], "errors": errors,
           "llm_tokens_used": 0}
    SWEEP_DIR.mkdir(parents=True, exist_ok=True)
    (SWEEP_DIR / f"{stamp}.json").write_text(json.dumps(rep, indent=2), encoding="utf-8")
    (SWEEP_DIR / f"{stamp}.md").write_text(render_md(stamp, names, current, d, errors), encoding="utf-8")
    last.write_text(json.dumps(rep, indent=2), encoding="utf-8")
    rec = audit.append("watchlist.swept", "watchlist_sweep", {
        "run_utc": stamp, "names": len(names), "findings": len(current), "new": len(d["new"]),
        "tickets": [f["ticket_id"] for f in d["new"] if f.get("ticket_id")], "errors": len(errors)})
    print(f"sweep {stamp}: {len(names)} names, {len(current)} findings, {len(d['new'])} new, "
          f"{len(d['resolved'])} resolved, {len(errors)} errors, {rep['seconds']}s -> artifacts/sweeps/{stamp}.md "
          f"(audit {rec['record_hash'][:12]})")
    if names and len(errored) == len(names):
        return 1
    return 2 if d["new"] else 0


def main() -> int:
    ap = argparse.ArgumentParser(description="Watchlist sweep: new adverse findings only")
    ap.add_argument("--watchlist", type=Path, default=ROOT / "config" / "watchlist.example.txt")
    ap.add_argument("--mode", choices=("turbo", "standard"), default="turbo")
    a = ap.parse_args()
    if not a.watchlist.exists():
        print(f"watchlist not found: {a.watchlist}", file=sys.stderr)
        return 1
    return asyncio.run(run(a.watchlist, a.mode))


if __name__ == "__main__":
    raise SystemExit(main())
