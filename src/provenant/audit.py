"""Hash-chained, append-only audit trail: artifacts/decision_audit.jsonl.

Each line: seq, timestamp_utc, event_type, actor, payload, payload_sha256, prev_hash ("GENESIS" first),
record_hash = sha256 of the canonical record without record_hash. Appends hold a cross-process file lock.
"""

from __future__ import annotations

import hashlib
import json
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from filelock import FileLock

from .config import ROOT
from .store import current_tenant

AUDIT_PATH = ROOT / "artifacts" / "decision_audit.jsonl"
_THREAD_LOCK = threading.Lock()


def _canon(obj: Any) -> str:
    return json.dumps(obj, sort_keys=True, separators=(",", ":"), ensure_ascii=False, default=str)


def _sha(s: str) -> str:
    return hashlib.sha256(s.encode("utf-8")).hexdigest()


def _last(path: Path) -> dict[str, Any] | None:
    if not path.exists() or path.stat().st_size == 0:
        return None
    with path.open("rb") as f:
        f.seek(0, 2)
        pos = f.tell()
        buf = b""
        while pos > 0:
            step = min(4096, pos)
            pos -= step
            f.seek(pos)
            buf = f.read(step) + buf
            lines = [ln for ln in buf.splitlines() if ln.strip()]
            if len(lines) >= 2 or pos == 0:
                return json.loads(lines[-1]) if lines else None
    return None


def append(event_type: str, actor: str, payload: dict[str, Any], path: Path | None = None) -> dict[str, Any]:
    path = path or AUDIT_PATH  # resolved per call so tests/ops can repoint it
    path.parent.mkdir(parents=True, exist_ok=True)
    if (tenant := current_tenant()) != "default" and "tenant" not in payload:
        payload = {**payload, "tenant": tenant}  # per-user records say whose they are; "default" stays unchanged
    with _THREAD_LOCK, FileLock(str(path) + ".lock", timeout=30):
        prev = _last(path)
        rec: dict[str, Any] = {
            "seq": (prev["seq"] + 1) if prev else 1,
            "timestamp_utc": datetime.now(UTC).isoformat(timespec="microseconds"),
            "event_type": event_type,
            "actor": actor,
            "payload": payload,
            "payload_sha256": _sha(_canon(payload)),
            "prev_hash": prev["record_hash"] if prev else "GENESIS",
        }
        rec["record_hash"] = _sha(_canon(rec))
        with path.open("a", encoding="utf-8", newline="\n") as f:
            f.write(_canon(rec) + "\n")
        return rec


def verify(path: Path | None = None) -> dict[str, Any]:
    """Recompute every hash. Returns the first broken line number (1-based) if the chain was tampered with."""
    path = path or AUDIT_PATH
    if not path.exists():
        return {"ok": True, "records": 0, "head": "GENESIS"}
    prev_hash, n = "GENESIS", 0
    with path.open("r", encoding="utf-8") as f:
        for lineno, line in enumerate(f, 1):
            if not line.strip():
                continue
            try:
                rec = json.loads(line)
                body = {k: v for k, v in rec.items() if k != "record_hash"}
                if rec["prev_hash"] != prev_hash:
                    return {"ok": False, "records": n, "broken_line": lineno, "reason": "prev_hash mismatch"}
                if _sha(_canon(rec["payload"])) != rec["payload_sha256"]:
                    return {"ok": False, "records": n, "broken_line": lineno, "reason": "payload hash mismatch"}
                if _sha(_canon(body)) != rec["record_hash"]:
                    return {"ok": False, "records": n, "broken_line": lineno, "reason": "record hash mismatch"}
            except (ValueError, KeyError, TypeError, AttributeError):
                return {"ok": False, "records": n, "broken_line": lineno, "reason": "unparseable record"}
            prev_hash, n = rec["record_hash"], n + 1
    # ponytail: tail truncation is not detectable without an external head anchor; publish `head` to pin it.
    return {"ok": True, "records": n, "head": prev_hash}


def main() -> int:  # make verify-audit
    rep = verify()
    print(json.dumps(rep, indent=2))
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    raise SystemExit(main())
