"""Passive preference capture (papers: RLHF, DPO, LoRA). No training happens here.

Writes TRL-DPO-shaped records (prompt, chosen, rejected) on three real events: citation repair, challenger revision,
human disposition. Each record links to the audit chain by hash and carries tenant_id so a firm's data stays separate.
"""

from __future__ import annotations

import hashlib
import json
import re
from collections import Counter
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from .store import current_tenant

PATH = Path("artifacts/preference_pairs.jsonl")
EVENTS = ("citation_repair", "challenger_revision", "human_disposition", "refine_selection")
REQUIRED = ("tenant_id", "role_adapter", "source_event", "prompt", "chosen", "rejected", "audit_record_hash")
_SCRUB = re.compile(
    r"(sk-[A-Za-z0-9_-]{6,}|gsk_[A-Za-z0-9]{6,}|mstrl_[A-Za-z0-9]{4,}|AIza[0-9A-Za-z_-]{10,}|"
    r"Bearer\s+[A-Za-z0-9._-]{8,}|xi-api-key\S*|[\w.+-]+@[\w-]+\.[\w.-]+|\+?\d[\d ()-]{8,}\d)"
)


def scrub(text: str) -> str:
    return _SCRUB.sub("[REDACTED]", str(text or ""))


def log_pair(
    event: str,
    prompt: str,
    chosen: str,
    rejected: str,
    audit_record_hash: str,
    policies: list[str] | None = None,
    tenant_id: str | None = None,
    role_adapter: str = "risk_diligence_l2",
    path: Path | None = None,
) -> dict[str, Any] | None:
    if event not in EVENTS:
        raise ValueError(f"event must be one of {EVENTS}")
    if not chosen.strip() or not rejected.strip() or chosen.strip() == rejected.strip():
        return None  # not a preference
    rec = {
        "tenant_id": tenant_id or current_tenant(),
        "role_adapter": role_adapter,
        "source_event": event,
        "prompt": scrub(prompt),
        "chosen": scrub(chosen),
        "rejected": scrub(rejected),
        "triggered_policies": sorted(set(policies or [])),
        "audit_record_hash": audit_record_hash,
        "timestamp_utc": datetime.now(UTC).strftime("%Y-%m-%dT%H:%M:%SZ"),
    }
    p = path or PATH
    p.parent.mkdir(parents=True, exist_ok=True)
    with p.open("a", encoding="utf-8") as f:  # ponytail: append-only, no lock; one writer process per state dir
        f.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def read_pairs(path: Path | None = None) -> tuple[list[dict[str, Any]], int]:
    """Valid records and the count of invalid lines skipped."""
    p, good, bad = path or PATH, [], 0
    if not p.exists():
        return [], 0
    for line in p.read_text(encoding="utf-8").splitlines():
        try:
            r = json.loads(line)
            ok = isinstance(r, dict) and all(r.get(k) for k in REQUIRED) and r["source_event"] in EVENTS
        except ValueError:
            ok = False
        good.append(r) if ok else None
        bad += not ok
    return good, bad


def stats(path: Path | None = None) -> dict[str, Any]:
    recs, bad = read_pairs(path)
    return {
        "pairs": len(recs),
        "invalid_lines": bad,
        "by_event": dict(Counter(r["source_event"] for r in recs)),
        "by_tenant": dict(Counter(r["tenant_id"] for r in recs)),
        "by_policy": dict(Counter(p for r in recs for p in r.get("triggered_policies", []))),
        "training": "offline, on the customer's own hardware; nothing is trained by Provenant",
    }


def split(recs: list[dict[str, Any]], val_frac: float = 0.1) -> tuple[list[dict], list[dict]]:
    """Deterministic, dedupe on (prompt, chosen, rejected); val chosen by hash so reruns never reshuffle."""
    seen, train, val = set(), [], []
    for r in recs:
        key = hashlib.sha256(f"{r['prompt']}\x00{r['chosen']}\x00{r['rejected']}".encode()).hexdigest()
        if key in seen:
            continue
        seen.add(key)
        (val if int(key[:8], 16) / 0xFFFFFFFF < val_frac else train).append(r)
    return train, val
