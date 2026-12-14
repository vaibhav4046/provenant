"""Early-warning indicators from docs/PREMORTEM.md, measured from Provenant's own state. No LLM, no key.

  python scripts/health_report.py [--json]      exit 0 = all green, 2 = at least one indicator breached
Run it daily next to the watchlist sweep (docs/SCHEDULING.md).
"""

from __future__ import annotations

import argparse
import json
import sys
import time
import urllib.request
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))
from provenant import audit, preference_logger  # noqa: E402
from provenant.config import get_settings  # noqa: E402
from provenant.store import Store  # noqa: E402

# name: (threshold, direction, why it matters)
THRESHOLDS = {
    "prepare_p95_ms": (15000, "max", "analysts stop using a tool slower than ~15 s per question"),
    "citation_fail_pct": (20, "max", "host model or packet drifting: drafts cite records that do not exist"),
    "escalation_pct": (50, "max", "alert fatigue: if most answers need sign-off, reviewers rubber-stamp"),
    "false_positive_close_pct": (30, "max", "rules too noisy: reviewers close escalations as false positives"),
    "abstain_pct": (60, "max", "graph coverage gap: the corpus no longer matches what users ask"),
    "oldest_pending_ticket_h": (24, "max", "human bottleneck: decisions wait longer than a working day"),
}


MIN_EVENTS = 20  # a rate from fewer events is noise, not a warning


def _pct(a: int, b: int) -> float | None:
    return round(100 * a / b, 1) if b >= MIN_EVENTS else None


def measure(store: Store) -> dict[str, float | None]:
    usage = store._x("SELECT tool, status, ms FROM usage")
    prep = sorted(r["ms"] for r in usage if r["tool"] == "provenant_prepare_evidence")
    commits = [r for r in usage if r["tool"] == "provenant_verify_and_commit"]
    tickets = store._x("SELECT status, disposition, created, rules FROM tickets")
    decided = [t for t in tickets if t["status"] == "DECIDED"]
    pending = [t for t in tickets if t["status"] == "PENDING"]
    return {
        "prepare_p95_ms": prep[int(0.95 * (len(prep) - 1))] if prep else None,
        "citation_fail_pct": _pct(sum(1 for t in tickets if "POL-006" in (t["rules"] or "")), len(commits)),
        "escalation_pct": _pct(sum(1 for r in commits if r["status"] == "HUMAN_APPROVAL_REQUIRED"), len(commits)),
        "false_positive_close_pct": _pct(
            sum(1 for t in decided if t["disposition"] == "CLOSE_FALSE_POSITIVE"), len(decided)
        ),
        "abstain_pct": _pct(sum(1 for r in usage if r["status"].startswith("ABSTAINED")), len(prep)),
        "oldest_pending_ticket_h": round((time.time() - min(t["created"] for t in pending)) / 3600, 1)
        if pending
        else None,
    }


def graph_up(url: str) -> bool:
    try:
        with urllib.request.urlopen(url, timeout=3) as r:  # noqa: S310 - local health URL from settings
            return r.status == 200
    except OSError:
        return False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args()
    s = get_settings()
    vals = measure(Store())
    report = {
        "graph_online": graph_up(s.hydradb_health_url),
        "audit_chain_ok": bool(audit.verify().get("ok")),
        "preference_pairs": preference_logger.stats()["pairs"],
        "indicators": {},
    }
    breached = [] if report["graph_online"] and report["audit_chain_ok"] else ["graph_online/audit_chain_ok"]
    for name, (limit, _, why) in THRESHOLDS.items():
        v = vals[name]
        bad = v is not None and v > limit
        report["indicators"][name] = {"value": v, "limit": limit, "status": "BREACH" if bad else "ok", "why": why}
        if bad:
            breached.append(name)
    report["breached"] = breached
    if a.json:
        print(json.dumps(report, indent=2))
    else:
        print(f"graph online: {report['graph_online']}   audit chain ok: {report['audit_chain_ok']}")
        for name, r in report["indicators"].items():
            print(f"  {r['status']:6s} {name:26s} {r['value']!s:>8} (limit {r['limit']})  {r['why']}")
    return 2 if breached else 0


if __name__ == "__main__":
    sys.exit(main())
