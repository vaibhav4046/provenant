"""A small, local job scheduler: the dashboard's "Activity" tab shows what it runs.

Jobs live in config/schedules.json (id, plain-words name, what it does, how often, the command). State (last run,
result, pause switch, running flag) lives in artifacts/schedules_state.json, written atomically. Nothing here talks
to the operating system's scheduler: run `python -m provenant.scheduler --loop` and it checks every 20 seconds.
Only commands from the config file run; the dashboard can start or pause a job but cannot change a command.
"""

from __future__ import annotations

import argparse
import json
import os
import subprocess
import sys
import threading
import time
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

from .config import ROOT

CONFIG = ROOT / "config" / "schedules.json"
STATE = ROOT / "artifacts" / "schedules_state.json"
_LOCK = threading.Lock()
OK_CODES = {0}
ATTENTION_CODES = {2}  # health and sweep jobs exit 2 when something needs a person: not a failure


def load_jobs(path: Path | None = None) -> list[dict[str, Any]]:
    p = path or CONFIG
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else []


def _state(path: Path | None = None) -> dict[str, Any]:
    p = path or STATE
    try:
        return json.loads(p.read_text(encoding="utf-8")) if p.exists() else {}
    except ValueError:  # a torn file after a hard stop: start clean, never crash the loop
        return {}


def _save(state: dict[str, Any], path: Path | None = None) -> None:
    p = path or STATE
    p.parent.mkdir(parents=True, exist_ok=True)
    tmp = p.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, indent=1, sort_keys=True), encoding="utf-8")
    tmp.replace(p)


def describe(job: dict[str, Any]) -> str:
    if job.get("daily_at"):
        return f"every day at {job['daily_at']} UTC"
    m = int(job.get("every_minutes", 60))
    if m % 60 == 0:
        h = m // 60
        return "every hour" if h == 1 else f"every {h} hours"
    return "every minute" if m == 1 else f"every {m} minutes"


def next_after(job: dict[str, Any], after: datetime) -> datetime:
    if job.get("daily_at"):
        hh, mm = (int(x) for x in str(job["daily_at"]).split(":"))
        t = after.replace(hour=hh, minute=mm, second=0, microsecond=0)
        return t if t > after else t + timedelta(days=1)
    return after + timedelta(minutes=int(job.get("every_minutes", 60)))


def _iso(t: datetime | None) -> str | None:
    return t.astimezone(UTC).strftime("%Y-%m-%dT%H:%M:%SZ") if t else None


def _parse(s: str | None) -> datetime | None:
    return datetime.fromisoformat(s.replace("Z", "+00:00")) if s else None


def overview(path_cfg: Path | None = None, path_state: Path | None = None) -> list[dict[str, Any]]:
    """What the dashboard shows for each job."""
    st = _state(path_state)
    out = []
    for job in load_jobs(path_cfg):
        s = st.get(job["id"], {})
        enabled = s.get("enabled", job.get("enabled", True))
        last = _parse(s.get("last_run"))
        nxt = _parse(s.get("next_run")) or (next_after(job, datetime.now(UTC)) if enabled else None)
        out.append(
            {
                "id": job["id"],
                "name": job["name"],
                "what": job["what"],
                "schedule": describe(job),
                "enabled": enabled,
                "last_run": _iso(last),
                "last_status": "running" if s.get("running_since") else s.get("last_status", "never"),
                "last_output": s.get("last_output", ""),
                "next_run": _iso(nxt) if enabled else None,
                "can_run_now": not s.get("running_since"),
            }
        )
    return out


def set_enabled(job_id: str, enabled: bool, path_cfg: Path | None = None, path_state: Path | None = None) -> bool:
    if job_id not in {j["id"] for j in load_jobs(path_cfg)}:
        raise KeyError(job_id)
    with _LOCK:
        st = _state(path_state)
        st.setdefault(job_id, {})["enabled"] = bool(enabled)
        if enabled:  # resuming never fires at once: the next slot comes from now
            job = next(j for j in load_jobs(path_cfg) if j["id"] == job_id)
            st[job_id]["next_run"] = _iso(next_after(job, datetime.now(UTC)))
        _save(st, path_state)
    return bool(enabled)


def run_job(job_id: str, path_cfg: Path | None = None, path_state: Path | None = None) -> dict[str, Any]:
    """Run one job now (blocking). Returns its state entry. A job that is already running is not started twice."""
    jobs = {j["id"]: j for j in load_jobs(path_cfg)}
    if job_id not in jobs:
        raise KeyError(job_id)
    job = jobs[job_id]
    with _LOCK:
        st = _state(path_state)
        entry = st.setdefault(job_id, {})
        if entry.get("running_since"):
            return entry
        entry["running_since"] = _iso(datetime.now(UTC))
        _save(st, path_state)
    cmd = [sys.executable if c == "{python}" else c for c in job["command"]]
    env = {**os.environ, "PYTHONUTF8": "1"}
    try:
        res = subprocess.run(  # noqa: S603 - the command comes from the repo's own config file only
            cmd,
            cwd=ROOT,
            env=env,
            capture_output=True,
            text=True,
            timeout=int(job.get("timeout_s", 600)),
            encoding="utf-8",
            errors="replace",
            check=False,
        )
        status = "ok" if res.returncode in OK_CODES else "attention" if res.returncode in ATTENTION_CODES else "failed"
        tail = ((res.stdout or "") + (res.stderr or "")).strip()[-700:]
    except subprocess.TimeoutExpired:
        status, tail = "failed", f"stopped: took longer than {job.get('timeout_s', 600)} seconds"
    now = datetime.now(UTC)
    with _LOCK:
        st = _state(path_state)
        entry = st.setdefault(job_id, {})
        entry.pop("running_since", None)
        entry.update(last_run=_iso(now), last_status=status, last_output=tail, next_run=_iso(next_after(job, now)))
        _save(st, path_state)
    return entry


def start_in_background(job_id: str, path_cfg: Path | None = None, path_state: Path | None = None) -> None:
    threading.Thread(target=run_job, args=(job_id, path_cfg, path_state), daemon=True).start()


def tick(path_cfg: Path | None = None, path_state: Path | None = None) -> list[str]:
    """Start every enabled job that is due. A job seen for the first time is only scheduled, never run at once."""
    started, now = [], datetime.now(UTC)
    with _LOCK:
        st = _state(path_state)
        changed = False
        for job in load_jobs(path_cfg):
            e = st.setdefault(job["id"], {})
            if not e.get("enabled", job.get("enabled", True)) or e.get("running_since"):
                continue
            nxt = _parse(e.get("next_run"))
            if nxt is None:
                e["next_run"] = _iso(next_after(job, now))
                changed = True
            elif nxt <= now:
                started.append(job["id"])
        if changed:
            _save(st, path_state)
    for jid in started:
        start_in_background(jid, path_cfg, path_state)
    return started


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--loop", action="store_true", help="check every 20 seconds until stopped")
    ap.add_argument("--run", metavar="JOB_ID", help="run one job now and print its result")
    a = ap.parse_args()
    if a.run:
        print(json.dumps(run_job(a.run), indent=1))
        return
    while True:
        tick()
        if not a.loop:
            return
        time.sleep(20)


if __name__ == "__main__":
    main()
